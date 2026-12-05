import json
import subprocess
import sys
import time
from pathlib import Path
from fastapi.testclient import TestClient
from aetherthermo.studio import create_app
from aetherthermo.examples import template
from aetherthermo.sdk import run_experiment
from aetherthermo.render import render_scene,SceneSpec,video

def test_cli_and_export(tmp_path):
    def run(*args):
        p=subprocess.run([sys.executable,"-m","aetherthermo.cli",*args],cwd=tmp_path,capture_output=True,text=True,check=True)
        return json.loads(p.stdout)
    run("new","test","--template","otto","--out","project with spaces")
    run("validate","project with spaces")
    result=run("run","project with spaces","--out","result")
    assert result["qualified"]
    assert result["input_sha256"]==run_experiment(template("otto"))["input_sha256"]
    run("render","result","--scene","cycle-ts","--out","result.svg")
    assert (tmp_path/"result.svg").stat().st_size>1000
    run("export","result","--out","bundle")
    assert run("verify","bundle")["verified"]

def test_api_security_and_actual_run(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app,base_url="http://127.0.0.1:8772") as c:
        assert c.get("/").status_code==200
        assert c.get("/static/app.js").status_code==200
        assert c.get("/api/v1/health",headers={"host":"evil.example"}).status_code==403
        n=c.get("/api/v1/session").json()["nonce"]
        assert c.post("/api/v1/projects",json={"id":"p","template":"otto"},headers={"Origin":"http://evil.example","X-Thermo-Nonce":n}).status_code==403
        h={"Origin":"http://127.0.0.1:8772","X-Thermo-Nonce":n}
        p=c.post("/api/v1/projects",json={"id":"p","template":"otto"},headers=h)
        assert p.status_code==200,p.text
        assert c.put("/api/v1/projects/p",json={"expected_revision":-1,"experiment":template("otto").to_dict()},headers=h).status_code==409
        j=c.post("/api/v1/projects/p/runs",json={"revision":0},headers=h).json()
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            job=c.get("/api/v1/jobs/"+j["job_id"]).json()
            if job["state"]!="running":break
            time.sleep(.1)
        assert job["state"]=="completed",job
        result=c.get("/api/v1/runs/"+j["run_id"]).json()
        assert result["qualified"]
        assert result["run_id"]==j["run_id"]
        assert c.get("/api/v1/projects/p/runs").json()[0]["run_id"]==j["run_id"]
        assert result["input_sha256"]==run_experiment(template("otto"))["input_sha256"]

def test_cpu_render_and_video(tmp_path):
    r=run_experiment(template("slab-insulated"))
    assert r["qualified"]
    render_scene(r,SceneSpec(width=800,height=450),tmp_path/"field.png")
    assert (tmp_path/"field.png").read_bytes().startswith(b"\x89PNG")
    # FFmpeg is an explicit requirement for the qualification lane.
    import os,shutil,pytest
    if not os.environ.get("AETHER_REQUIRE_VIDEO") and not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("local video tools not installed; qualification requires them")
    m=video(r,SceneSpec(width=640,height=360),tmp_path/"field.mp4",fps=30,seconds=2)
    assert m["frames"]==60
    if os.environ.get("AETHER_SCREENSHOTS"):
        evidence=Path(os.environ["AETHER_SCREENSHOTS"]);evidence.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(tmp_path/"field.mp4",evidence/"field.mp4")
        (evidence/"field-video.json").write_text(json.dumps(m),encoding="utf-8")
    from aetherthermo.storage import export_bundle,verify_bundle
    from aetherthermo.contracts import DomainError
    import copy,pytest
    bundle=tmp_path/"video-bundle"
    export_bundle(r,bundle,media={"field.mp4":{"path":tmp_path/"field.mp4","manifest":m}})
    assert verify_bundle(bundle)==r
    bad=copy.deepcopy(m);bad["frame_map"][2]["source_time_s"]=-1
    with pytest.raises(DomainError):export_bundle(r,tmp_path/"bad-video",media={"field.mp4":{"path":tmp_path/"field.mp4","manifest":bad}})

def test_cycle_video_qualification(tmp_path):
    import os,pytest
    if not os.environ.get("AETHER_REQUIRE_VIDEO"):pytest.skip("integrated video qualification")
    r=run_experiment(template("otto"))
    m=video(r,SceneSpec(kind="cycle-pv",width=640,height=360),tmp_path/"otto.mp4",fps=30,seconds=2)
    assert m["frames"]==60
    assert m["source_indices"][0]==0 and m["source_indices"][-1]==3
    assert len(m["frame_map"])==60 and len({x["sha256"] for x in m["frame_map"]})>4
    assert m["frame_map"][-1]["reveal_fraction"]==1
    if os.environ.get("AETHER_SCREENSHOTS"):
        import shutil
        evidence=Path(os.environ["AETHER_SCREENSHOTS"]);evidence.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(tmp_path/"otto.mp4",evidence/"otto.mp4")
        (evidence/"otto-video.json").write_text(json.dumps(m),encoding="utf-8")

def test_video_cancel_never_publishes_manifest(tmp_path):
    import pytest
    from aetherthermo.contracts import DomainError
    r=run_experiment(template("otto"));p=tmp_path/"cancel.mp4"
    with pytest.raises(DomainError) as err:video(r,SceneSpec(width=640,height=360),p,cancel=lambda:True)
    assert err.value.code=="CANCELLED"
    assert not p.exists() and not p.with_suffix(".manifest.json").exists()

def _hold_worker(path,cancel):
    from pathlib import Path
    import time
    Path(path).write_text("staged",encoding="utf-8")
    while not cancel.is_set():time.sleep(.02)

def test_worker_cancel_and_capacity(tmp_path):
    import pytest
    from aetherthermo.studio import JobManager
    from aetherthermo.contracts import DomainError
    manager=JobManager(tmp_path/"pending",limit=1,timeout=20)
    final=tmp_path/"result.json"
    try:
        job=manager.start(_hold_worker,lambda stage:(str(stage),),final,"run")
        with pytest.raises(DomainError) as err:manager.start(_hold_worker,lambda stage:(str(stage),),tmp_path/"other.json","run")
        assert err.value.code=="RESOURCE_LIMIT"
        assert manager.cancel(job)["state"]=="cancelled"
        assert not manager.jobs[job]["process"].is_alive()
        assert not final.exists()
        assert manager.cancel(job)["state"]=="cancelled"
    finally:manager.shutdown()

def test_media_bundle_and_portrait(tmp_path):
    import pytest
    from PIL import Image
    from aetherthermo.storage import export_bundle,verify_bundle
    from aetherthermo.contracts import DomainError
    r=run_experiment(template("otto"))
    path=tmp_path/"figure.png"
    record=render_scene(r,SceneSpec("cycle-pv",1080,1920,transparent=True),path)
    with Image.open(path) as image:
        assert image.size==(1080,1920) and image.mode=="RGBA"
        assert image.getpixel((0,0))[3]==0
    bundle=tmp_path/"bundle";export_bundle(r,bundle,media={"figure.png":{"path":path,"manifest":record}})
    assert verify_bundle(bundle)==r
    (bundle/"media"/"figure.png").write_bytes(b"tamper")
    with pytest.raises(DomainError):verify_bundle(bundle)
    svg=tmp_path/"figure.svg";render_scene(r,SceneSpec("cycle-ph",1080,1920),svg)
    assert '1080' in svg.read_text(encoding="utf-8") or '777.6pt' in svg.read_text(encoding="utf-8")
def test_worker_deadline_preserves_committed(tmp_path):
    from aetherthermo.studio import JobManager
    manager=JobManager(tmp_path/"pending",limit=1,timeout=.1)
    final=tmp_path/"prior.json";final.write_text("prior")
    try:
        job=manager.start(_hold_worker,lambda stage:(str(stage),),final,"run")
        deadline=time.monotonic()+15
        while manager.status(job)["state"]=="running" and time.monotonic()<deadline:time.sleep(.05)
        assert manager.status(job)["state"]=="failed"
        assert "deadline" in manager.status(job)["message"]
        assert final.read_text()=="prior" and not manager.jobs[job]["process"].is_alive()
    finally:manager.shutdown()

def test_all_installed_gallery_cli(tmp_path):
    from aetherthermo.examples import TEMPLATES
    for name in TEMPLATES:
        folder=tmp_path/name
        subprocess.run([sys.executable,"-m","aetherthermo.cli","new",name,"--template",name,"--out",str(folder)],cwd=tmp_path,check=True,capture_output=True)
        p=subprocess.run([sys.executable,"-m","aetherthermo.cli","run",str(folder),"--json"],cwd=tmp_path,capture_output=True,text=True,check=True)
        result=json.loads(p.stdout);direct=run_experiment(template(name))
        assert result["qualified"] and result["input_sha256"]==direct["input_sha256"] and result["values"]==direct["values"]

def test_media_subprocess_cancellation_reaps(tmp_path):
    import pytest
    from aetherthermo.render import _capture_cancel
    from aetherthermo.contracts import DomainError
    start=time.monotonic()
    def cancel():
        if time.monotonic()-start>.25:raise DomainError("cancelled","CANCELLED")
    with pytest.raises(DomainError,match="cancelled"):
        _capture_cancel([sys.executable,"-c","import time;time.sleep(60)"],cancel,10)
    assert time.monotonic()-start<5

def test_video_refuses_overwrite(tmp_path):
    import pytest
    from aetherthermo.contracts import DomainError
    import shutil
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):pytest.skip("video tools unavailable")
    p=tmp_path/"prior.mp4";p.write_bytes(b"prior")
    with pytest.raises(DomainError,match="destination exists"):
        video(run_experiment(template("otto")),SceneSpec(width=640,height=360),p)
    assert p.read_bytes()==b"prior"
