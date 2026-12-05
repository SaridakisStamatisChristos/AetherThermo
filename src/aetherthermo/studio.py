"""Local-only API and spawn-safe bounded jobs. No remote or executable imports."""
import hashlib
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from pathlib import Path
import re
import secrets
import threading
import time
import uuid
from importlib.resources import files
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from .contracts import DomainError,strict_loads,canonical
from .sdk import Experiment,run_experiment,available_capabilities,compare_runs
from .examples import TEMPLATES,template,INVALID_TEMPLATES
from .storage import save_project,read_json,atomic_write,contained
from .render import SceneSpec

def child_run(exp, path, rid, pid, revision, cancel):
    result=run_experiment(exp,cancel=cancel.is_set)
    if cancel.is_set():return
    result['run_id']=rid
    result['project']={'id':pid,'revision':revision}
    atomic_write(path,canonical(result))

def child_render(result_path,scene,path,fmt,fps,seconds,cancel):
    from .render import render_scene,video
    result=read_json(result_path)
    if cancel.is_set():return
    if fmt=="mp4":video(result,SceneSpec(**scene),path,fps,seconds,cancel=cancel.is_set)
    elif fmt in ("csv","npz","json"):
        from .exchange import export_result
        export_result(result,path,format=fmt)
    else:render_scene(result,SceneSpec(**scene),path)

def child_refinement(result_path,path,cancel):
    from .thermal import slab_refinement
    from .contracts import ACTIVE_CANCEL
    result=read_json(result_path)
    token=ACTIVE_CANCEL.set(cancel.is_set)
    try:values=slab_refinement(result["input"]["parameters"])
    finally:ACTIVE_CANCEL.reset(token)
    if not cancel.is_set():
        atomic_write(path,canonical({"input_sha256":result["input_sha256"],"values":values}))

class JobManager:
    def __init__(self,root,limit=2,timeout=180):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.limit=limit;self.timeout=timeout;self.jobs={};self.lock=threading.RLock()
        self.context=mp.get_context("spawn")
    def start(self,target,args_builder,final,kind):
        with self.lock:
            if len(self.jobs)>=256:raise DomainError("job history limit; restart studio","RESOURCE_LIMIT")
            if sum(j["state"]=="running" for j in self.jobs.values())>=self.limit:raise DomainError("worker cap reached","RESOURCE_LIMIT")
            jid=uuid.uuid4().hex;work=self.root/("pending-"+jid);work.mkdir()
            stage=work/final.name
            cancel=self.context.Event()
            process=self.context.Process(target=target,args=(*args_builder(stage),cancel),daemon=True)
            j={"id":jid,"state":"running","kind":kind,"process":process,"cancel":cancel,"stage":stage,"final":final,"started":time.monotonic(),"message":None}
            try:process.start()
            except BaseException:
                work.rmdir();raise
            self.jobs[jid]=j
            threading.Thread(target=self.monitor,args=(jid,),daemon=True).start()
            return jid
    def stop(self,j):
        p=j["process"];j["cancel"].set()
        p.join(3)
        if p.is_alive():p.terminate();p.join(2)
        if p.is_alive():p.kill()
        p.join()
    def monitor(self,jid):
        with self.lock:j=self.jobs[jid]
        p=j["process"]
        ready=wait([p.sentinel],timeout=self.timeout)
        with self.lock:
            if j["state"]=="running":
                if ready:p.join(timeout=2)
                if not ready or p.is_alive():
                    self.stop(j);j["state"]="failed";j["message"]="deadline exceeded"
                elif p.exitcode==0 and j["stage"].is_file():
                    try:
                        import os
                        j["final"].parent.mkdir(parents=True,exist_ok=True)
                        manifest=j["stage"].with_suffix(".manifest.json")
                        final_manifest=j["final"].with_suffix(".manifest.json")
                        if j["final"].exists() or (manifest.exists() and final_manifest.exists()):
                            raise FileExistsError("immutable job destination already exists")
                        published_manifest=False
                        try:
                            if manifest.exists():os.replace(manifest,final_manifest);published_manifest=True
                            os.replace(j["stage"],j["final"])
                        except OSError:
                            if published_manifest:final_manifest.unlink(missing_ok=True)
                            raise
                        j["state"]="completed"
                    except OSError as exc:j["state"]="failed";j["message"]=str(exc)
                else:j["state"]="failed";j["message"]="worker failed"
            import shutil
            shutil.rmtree(j["stage"].parent,ignore_errors=True)
    def status(self,jid):
        with self.lock:
            if jid not in self.jobs:raise HTTPException(404,"unknown job")
            j=self.jobs[jid]
            return {k:j[k] for k in ("id","state","kind","message")}|{"artifact":j["final"].stem if j["state"]=="completed" else None}
    def cancel(self,jid):
        with self.lock:
            if jid not in self.jobs:raise HTTPException(404,"unknown job")
            j=self.jobs[jid]
            if j["state"]=="running":
                j["state"]="cancelled";self.stop(j)
            return self.status(jid)
    def shutdown(self):
        with self.lock:
            for j in self.jobs.values():
                if j["state"]=="running":j["state"]="cancelled";self.stop(j)

def create_app(workspace="workspace",port=8772):
    root=Path(workspace).resolve();root.mkdir(parents=True,exist_ok=True)
    app=FastAPI(title="AetherThermo",docs_url=None,redoc_url=None,openapi_url=None)
    nonce=secrets.token_urlsafe(32)
    jobs=JobManager(root/"pending")
    app.state.jobs=jobs
    app.state.nonce=nonce
    origins={f"http://127.0.0.1:{port}",f"http://localhost:{port}"}
    hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
    @app.middleware("http")
    async def guard(req,call_next):
        if req.headers.get("host") not in hosts:return JSONResponse({"error":"invalid host"},403)
        if req.method not in ("GET","HEAD"):
            if req.headers.get("origin") not in origins or not secrets.compare_digest(req.headers.get("x-thermo-nonce",""),nonce):
                return JSONResponse({"error":"origin or nonce rejected"},403)
            try:
                if int(req.headers.get("content-length","0"))>8_000_000:return JSONResponse({"error":"body limit"},413)
            except ValueError:return JSONResponse({"error":"invalid content length"},400)
        res=await call_next(req)
        res.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        res.headers["X-Content-Type-Options"]="nosniff"
        res.headers["Cache-Control"]="no-store"
        return res
    @app.exception_handler(DomainError)
    async def domain(req,exc):
        return JSONResponse({"code":exc.code,"message":str(exc)},status_code=409 if exc.code=="CONFLICT" else 413 if exc.code=="RESOURCE_LIMIT" else 422)
    async def body(req):
        data=bytearray()
        async for chunk in req.stream():
            data.extend(chunk)
            if len(data)>8_000_000:raise DomainError("request limit","RESOURCE_LIMIT")
        obj=strict_loads(data)
        if not isinstance(obj,dict):raise DomainError("object required")
        return obj
    def safe_id(val):
        if not isinstance(val,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",val):raise DomainError("invalid ID")
        return val
    def project_path(pid):return contained(root,"projects/"+safe_id(pid))
    def run_path(rid):return contained(root,"runs/"+safe_id(rid)+".json")
    def get(path):
        if not path.is_file():raise HTTPException(404,"not found")
        return read_json(path)
    @app.get("/")
    def index():return Response(files("aetherthermo").joinpath("static/index.html").read_text(encoding="utf-8"),media_type="text/html")
    @app.get("/static/{name}")
    def static(name:str):
        if name not in ("app.js","style.css"):raise HTTPException(404)
        return Response(files("aetherthermo").joinpath("static/"+name).read_text(encoding="utf-8"),media_type="text/javascript" if name.endswith(".js") else "text/css")
    @app.get("/api/v1/session")
    def session():return {"nonce":nonce}
    @app.get("/api/v1/health")
    def health():return {"alive":True}
    @app.get("/api/v1/capabilities")
    def capabilities():return available_capabilities()
    @app.get("/api/v1/examples")
    def examples():return TEMPLATES
    @app.get("/api/v1/invalid-examples")
    def invalid_examples():return INVALID_TEMPLATES
    @app.post("/api/v1/projects")
    async def create(req:Request):
        d=await body(req);pid=safe_id(d.get("id"))
        exp=template(d["template"]) if "template" in d else Experiment.from_dict(d.get("experiment"))
        return save_project(project_path(pid),exp)
    @app.get("/api/v1/projects/{pid}")
    def project(pid:str):return get(project_path(pid)/"project.json")
    @app.put("/api/v1/projects/{pid}")
    async def update(pid:str,req:Request):
        d=await body(req)
        if type(d.get("expected_revision")) is not int:raise DomainError("expected_revision required")
        return save_project(project_path(pid),Experiment.from_dict(d["experiment"]),d["expected_revision"])
    @app.post("/api/v1/state")
    async def state_query(req:Request):
        d=await body(req);return run_experiment(Experiment("state",d))
    @app.post("/api/v1/projects/{pid}/runs")
    async def start(pid:str,req:Request):
        d=await body(req);p=project(pid)
        if type(d.get("revision")) is not int or d.get("revision")!=p["revision"]:raise DomainError("stale revision","CONFLICT")
        exp=Experiment.from_dict(p["experiment"]).to_dict();rid=uuid.uuid4().hex
        jid=jobs.start(child_run,lambda stage:(exp,str(stage),rid,pid,p['revision']),run_path(rid),"run")
        return {"job_id":jid,"run_id":rid,"revision":p["revision"]}
    @app.get("/api/v1/jobs/{jid}")
    def status(jid:str):return jobs.status(jid)
    @app.post("/api/v1/jobs/{jid}/cancel")
    def cancel(jid:str):return jobs.cancel(jid)
    @app.get("/api/v1/projects/{pid}/runs")
    def history(pid:str):
        project(pid)
        folder=contained(root,"runs")
        rows=[]
        if folder.is_dir():
            for path in sorted(folder.glob("*.json"),key=lambda x:x.stat().st_mtime,reverse=True)[:256]:
                if path.is_symlink():continue
                value=read_json(path)
                origin=value.get("project",{})
                if origin.get("id")==pid:rows.append({"run_id":value["run_id"],"revision":origin["revision"],"status":value["status"]})
        return list(reversed(rows))
    @app.get("/api/v1/runs/{rid}")
    def run(rid:str):return get(run_path(rid))
    @app.get("/api/v1/compare/{a}/{b}")
    def compare(a:str,b:str,policy:str="strict"):return compare_runs(run(a),run(b),comparison_policy=policy)
    @app.post("/api/v1/runs/{rid}/exports")
    async def export(rid:str,req:Request):
        d=await body(req);run(rid)
        fmt=d.get("format","svg")
        if fmt not in ("svg","png","mp4","csv","npz","json"):raise DomainError("unsupported format")
        scene=d.get("scene",{})
        from .schema import validate
        validate("scene",scene);SceneSpec(**scene)
        aid=uuid.uuid4().hex+"."+fmt
        final=contained(root,"exports/"+aid)
        jid=jobs.start(child_render,lambda stage:(str(run_path(rid)),scene,str(stage),fmt,d.get("fps",24),d.get("seconds",3)),final,"export")
        return {"job_id":jid,"artifact_id":aid}
    @app.post("/api/v1/runs/{rid}/refinement")
    async def refinement(rid:str,req:Request):
        d=await body(req);result=run(rid)
        if d or result["model_id"]!="slab" or not result["qualified"]:raise DomainError("qualified slab run required")
        aid=uuid.uuid4().hex+".json"
        final=contained(root,"exports/"+aid)
        jid=jobs.start(child_refinement,lambda stage:(str(run_path(rid)),str(stage)),final,"refinement")
        return {"job_id":jid,"artifact_id":aid}
    @app.get("/api/v1/artifacts/{aid}")
    def artifact(aid:str):
        if not re.fullmatch(r"[a-f0-9]{32}\.(svg|png|mp4|csv|npz|json)",aid):raise HTTPException(404)
        p=contained(root,"exports/"+aid)
        if not p.is_file():raise HTTPException(404)
        return FileResponse(p,filename=aid,content_disposition_type="inline")
    @app.on_event("shutdown")
    def shutdown():jobs.shutdown()
    return app

def serve(workspace,port):
    import uvicorn
    uvicorn.run(create_app(workspace,port),host="127.0.0.1",port=port)
