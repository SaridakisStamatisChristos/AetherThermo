"""CPU diagrams and timelines driven solely by frozen computed results."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile
import math
import time
import numpy as np
from .contracts import DomainError,digest,integer
from .storage import atomic_write
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .scene import SceneSpec

def plot(result,scene=SceneSpec(),frame=None,*,reveal=None):
    if frame is None:frame=scene.frame
    v=result.get("values")
    if v is None or result["status"] not in ("VALID","VALID_WITH_WARNINGS","PARTIAL_DOMAIN"):raise DomainError("no valid computed data to plot")
    kind=result["model_id"]
    dark=scene.theme=="dark"
    with plt.style.context("dark_background" if dark else "default"):
        fig,ax=plt.subplots(figsize=(scene.width/100,scene.height/100),dpi=100,layout="constrained")
        fig.patch.set_facecolor("#101922" if dark else "#ffffff");ax.set_facecolor("#162331" if dark else "#f8fafc")
        color="#58c4dd" if dark else "#126d9a"
        ax.grid(alpha=.22)
        if scene.kind=="diagnostics":
            checks=v.get("residuals",[])
            if not checks:raise DomainError("no residuals to display")
            ratio=[abs(c["value"])/c["tolerance"] for c in checks]
            xx=v.get("times") if len(v.get("times",[]))==len(checks) else list(range(1,len(checks)+1))
            ax.plot(xx,ratio,"o-",color=color,label="|residual| / tolerance");ax.axhline(1,color="#e17d54",ls="--",label="Acceptance limit")
            ax.set(xlabel="Time (s)" if len(v.get("times",[]))==len(checks) else "Residual index",ylabel="Normalized residual (dimensionless)");ax.legend()
        elif scene.kind=="energy" and kind=="lumped":
            ax.plot(v["times"],v["heat"],label="Net heat into body");ax.plot(v["times"],v["storage"],"--",label="Stored energy change");ax.set(xlabel="Time (s)",ylabel="Energy (J)");ax.legend()
        elif kind in ("otto","brayton","rankine","refrigeration","closed_process"):
            axes={"cycle-pv":("v","p","Specific volume (m³/kg)","Pressure (Pa)"),
                  "cycle-ts":("s","T","Specific entropy (J/kg K)","Temperature (K)"),
                  "cycle-ph":("h","p","Specific enthalpy (J/kg)","Pressure (Pa)")}
            x,y,xl,yl=axes.get(scene.kind,axes["cycle-pv"] if kind=="closed_process" else axes["cycle-ts"])
            states=v["states"]
            if "path" in v:
                path=v["path"]
                if frame is not None:path=path[:max(1,frame+1)]
                ax.plot([s[x] for s in path],[s[y] for s in path],color=color,lw=2,label="Equilibrium path")
            else:
                legs=v["legs"] if frame is None else v["legs"][:frame+1]
                for i,l in enumerate(legs):
                    a,b=l["inlet"],l["outlet"]
                    if l.get("path"):
                        pts=l["path"]
                        if reveal is not None and i==len(legs)-1:pts=pts[:max(1,1+round(reveal*(len(pts)-1)))]
                        ax.plot([s[x] for s in pts],[s[y] for s in pts],color=color,lw=2,label="Equilibrium path" if not any(z.get("path") for z in legs[:i]) else None)
                    else:
                        end=b if reveal is None or i!=len(legs)-1 else {k:a[k]+reveal*(b[k]-a[k]) for k in (x,y)}
                        ax.plot([a[x],end[x]],[a[y],end[y]],color=color,ls="--",label="Schematic endpoints" if not any(not z.get("path") for z in legs[:i]) else None)
                    ax.annotate("",xy=(end[x],end[y]) if not l.get("path") else (b[x],b[y]),xytext=(a[x],a[y]),arrowprops={"arrowstyle":"->","color":color,"linestyle":"--","alpha":0 if l.get("path") else .8})
            ax.scatter([s[x] for s in states],[s[y] for s in states],color="#ffad66",zorder=3)
            for i,s in enumerate(states):ax.annotate(str(i+1),(s[x],s[y]),xytext=(6,6),textcoords="offset points")
            ax.set(xlabel=xl,ylabel=yl)
            if scene.log_pressure and y=="p":ax.set_yscale("log")
            ax.legend()
        elif kind=="slab":
            a=np.asarray(v["T"]);t=v["times"]
            if scene.kind=="profile" or frame is not None:
                i=len(t)-1 if frame is None else integer(frame,"frame",0,len(t)-1)
                ax.plot(v["x"],a[i],color=color,lw=2);ax.set(xlabel="Cell center (m)",ylabel="Temperature (K)",ylim=(float(a.min())-1,float(a.max())+1),title=f"t = {t[i]:.6g} s")
            elif len(t)>1:
                im=ax.pcolormesh(v["x"],t,a,shading="nearest",cmap="inferno")
                fig.colorbar(im,ax=ax,label="Temperature (K)");ax.set(xlabel="Cell center (m)",ylabel="Time (s)")
            else:ax.plot(v["x"],a[0],color=color);ax.set(xlabel="Cell center (m)",ylabel="Temperature (K)")
        elif kind=="lumped":
            i=len(v["times"]) if frame is None else frame+1
            ax.plot(v["times"][:i],v["T"][:i],color=color,lw=2);ax.set(xlabel="Time (s)",ylabel="Temperature (K)",xlim=(0,max(v["times"][-1],1e-9)),ylim=(min(v["T"])-1,max(v["T"])+1))
        elif kind=="resistance":
            ax.plot(range(len(v["temperatures"])),v["temperatures"],"o-",color=color)
            ax.set(xlabel="Resistance interface index (schematic spacing)",ylabel="Temperature (K)")
        elif kind=="exchanger":
            p=result["input"]["parameters"]
            profile=v.get("profile")
            if profile:
                ax.plot(profile["coordinate"],profile["hot_K"],color="#ff955c",label="Hot stream →")
                ax.plot(profile["coordinate"],profile["cold_K"],color=color,label="Cold stream ←" if v["configuration"]=="counterflow" else "Cold stream →")
                ax.set(xlabel="Normalized cumulative conductance (UA)",ylabel="Temperature (K)")
            else:
                ax.plot([0,1],[p["T_h"],v["T_hot_out"]],"o--",color="#ff955c",label="Hot endpoints")
                cold=[p["T_c"],v["T_cold_out"]] if v["configuration"]=="parallel" else [v["T_cold_out"],p["T_c"]]
                ax.plot([0,1],cold,"o--",color=color,label="Cold endpoints")
                ax.set(xlabel="Terminal location (schematic)",ylabel="Temperature (K)")
            ax.legend()
        elif kind in ("saturation","sweep"):
            groups=[("liquid",v["liquid"]),("vapor",v["vapor"])] if kind=="saturation" else [("sweep",v)]
            for label,group in groups:
                rows=group["rows"]
                if kind=="saturation":
                    ax.plot([r["state"]["s"] if r["valid"] else np.nan for r in rows],[r["state"]["T"] if r["valid"] else np.nan for r in rows],label=label)
                    ax.set(xlabel="Specific entropy (J/kg K)",ylabel="Temperature (K)")
                else:
                    ax.plot([r["coordinate"] for r in rows],[r["state"]["h"] if r["valid"] else np.nan for r in rows],label="Enthalpy")
                    ax.set(xlabel=result["input"]["parameters"]["axis"]+" (SI)",ylabel="Specific enthalpy (J/kg)")
            ax.legend()
        elif kind in ("state","steady_component"):
            s=v if kind=="state" else v["outlet"]
            ax.axis("off")
            ax.text(.05,.95,"\n".join(f"{k:>4}   {s[k]:.7g} {u}" for k,u in [("T","K"),("p","Pa"),("rho","kg/m³"),("h","J/kg"),("u","J/kg"),("s","J/kg K")]),va="top",family="monospace",fontsize=16,transform=ax.transAxes)
        else:raise DomainError("no scene for this model")
        if scene.transparent:
            fig.patch.set_alpha(0);ax.patch.set_alpha(0)
        fig.suptitle(result["input"]["title"],fontsize=14 if scene.width<scene.height else 17,fontweight="bold",wrap=True)
        fig.text(.02,.005,f"{kind}  |  {result['status']}  |  {result['input_sha256'][:12]}",fontsize=8)
        return fig

def render_scene(result,scene,target):
    if isinstance(scene,dict):scene=SceneSpec(**scene)
    target=Path(target)
    if target.suffix.lower() not in (".png",".svg"):raise DomainError("unsupported still format")
    target.parent.mkdir(parents=True,exist_ok=True)
    fig=plot(result,scene)
    try:
        from io import BytesIO
        stream=BytesIO()
        with matplotlib.rc_context({"svg.hashsalt":"aetherthermo"}):
            fig.savefig(stream,format=target.suffix[1:],dpi=100,transparent=scene.transparent,metadata={"Date":None} if target.suffix==".svg" else {})
        atomic_write(target,stream.getvalue())
    finally:plt.close(fig)
    from dataclasses import asdict
    return {"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"result_sha256":digest(result),"scene_sha256":digest(asdict(scene)),"scene":asdict(scene),"format":target.suffix[1:]}

def _capture_cancel(args,check_cancel,timeout):
    """Bound and reap external command even when cancellation arrives during probing."""
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        deadline=time.monotonic()+timeout
        try:
            while True:
                check_cancel()
                try:
                    output,error=proc.communicate(timeout=.1)
                    if proc.returncode:raise DomainError("external media command failed","NUMERICAL_FAILURE")
                    return output
                except subprocess.TimeoutExpired:
                    if time.monotonic()>=deadline:raise DomainError("external media command deadline","RESOURCE_LIMIT")
        finally:
            if proc.poll() is None:proc.kill();proc.communicate()

def video(result,scene,target,fps=24,seconds=3,*,cancel=None):
    fps=integer(fps,"fps",1,60);seconds=integer(seconds,"seconds",1,30)
    def check_cancel():
        if cancel is not None and cancel():raise DomainError("video cancelled","CANCELLED")
    check_cancel()
    count=fps*seconds
    if count>360:raise DomainError("video frame budget","RESOURCE_LIMIT")
    if scene.width%2 or scene.height%2:raise DomainError("video dimensions must be even")
    if count*scene.width*scene.height*4>2_000_000_000:raise DomainError("video disk budget","RESOURCE_LIMIT")
    ffmpeg=shutil.which("ffmpeg");probe=shutil.which("ffprobe")
    if not ffmpeg or not probe:raise DomainError("FFmpeg/ffprobe unavailable","UNSUPPORTED_MODEL")
    v=result["values"]
    if "path" in v:n=len(v["path"])
    elif "legs" in v:n=len(v["legs"])
    elif "times" in v:n=len(v["times"])
    else:raise DomainError("no supported timeline")
    target=Path(target)
    if target.suffix.lower()!=".mp4":raise DomainError("MP4 required")
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists() or target.with_suffix(".manifest.json").exists():raise DomainError("video destination exists","CONFLICT")
    encoder=_capture_cancel([ffmpeg,"-version"],check_cancel,10).decode("utf-8",errors="replace").splitlines()[0]
    indices=[round(i*(n-1)/max(1,count-1)) for i in range(count)]
    reveals=[None]*count
    if "legs" in v:
        positions=[i*n/max(1,count-1) for i in range(count)]
        indices=[min(n-1,int(t)) for t in positions]
        reveals=[min(1.,t-j) for t,j in zip(positions,indices)]
    frame_hashes=[]
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        tmp=Path(tmp)
        for i,j in enumerate(indices):
            check_cancel()
            fig=plot(result,scene,j,reveal=reveals[i])
            try:fig.savefig(tmp/f"frame_{i:06d}.png",dpi=100)
            finally:plt.close(fig)
            frame_hashes.append(hashlib.sha256((tmp/f"frame_{i:06d}.png").read_bytes()).hexdigest())
        out=tmp/"video.mp4"
        args=[ffmpeg,"-nostdin","-v","error","-framerate",str(fps),"-i",str(tmp/"frame_%06d.png"),"-c:v","libx264","-pix_fmt","yuv420p","-threads","2",str(out)]
        with subprocess.Popen(args) as proc:
            deadline=time.monotonic()+180
            try:
                while proc.poll() is None:
                    check_cancel()
                    if time.monotonic()>deadline:raise DomainError("video encoder deadline exceeded","RESOURCE_LIMIT")
                    time.sleep(.05)
                if proc.returncode:raise DomainError("video encoder failed","NUMERICAL_FAILURE")
            finally:
                if proc.poll() is None:
                    proc.kill();proc.wait()
        check_cancel()
        meta=json.loads(_capture_cancel([probe,"-v","error","-count_frames","-select_streams","v:0","-show_streams","-of","json",str(out)],check_cancel,30))["streams"][0]
        if int(meta["nb_read_frames"])!=count or meta["codec_name"]!="h264" or meta["width"]!=scene.width or meta["height"]!=scene.height:raise DomainError("video verification failed","NUMERICAL_FAILURE")
        if abs(float(meta["duration"])-count/fps)>1/fps:raise DomainError("duration verification failed","NUMERICAL_FAILURE")
        check_cancel()
        raw=out.read_bytes()
    from dataclasses import asdict
    manifest={"scene_sha256":digest(asdict(scene)),"scene":asdict(scene),"sha256":hashlib.sha256(raw).hexdigest(),"result_sha256":digest(result),"fps":fps,"frames":count,"source_indices":indices,"frame_map":[{"index":i,"presentation_s":i/fps,"source_index":j,"source_time_s":v["times"][j] if "times" in v else None,"reveal_fraction":reveals[i],"sha256":frame_hashes[i]} for i,j in enumerate(indices)],"timeline":"actual sample snap" if "times" in v else "pedagogical path or schematic endpoint reveal; not physical time","encoder":encoder,"probe":meta}
    check_cancel()
    atomic_write(target,raw)
    try:
        atomic_write(target.with_suffix(".manifest.json"),json.dumps(manifest,allow_nan=False).encode())
    except BaseException:
        target.unlink(missing_ok=True);raise
    return manifest
