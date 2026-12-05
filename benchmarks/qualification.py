"""Handoff-sized workloads; budgets are targets, not claims about runner hardware."""
import json,platform,sys,os,statistics,time,subprocess,tempfile,cProfile,pstats,io
from pathlib import Path
import numpy as np
from aetherthermo.contracts import FluidSpec
from aetherthermo.batch import ideal_tp,exchanger_duty
from aetherthermo.properties import state
from aetherthermo.thermal import slab,exchanger
from aetherthermo.examples import template
from aetherthermo.sdk import run_experiment
from aetherthermo.render import render_scene,SceneSpec

def cpu():
    if sys.platform=="win32":
        return subprocess.check_output(["powershell","-NoProfile","-Command","(Get-CimInstance Win32_Processor).Name"],text=True,timeout=30).strip()
    if Path("/proc/cpuinfo").exists():
        for l in Path("/proc/cpuinfo").read_text().splitlines():
            if l.startswith("model name"):return l.split(":",1)[1].strip()
    return platform.processor() or platform.machine()

def measure(fn,n,budget):
    fn()
    samples=[]
    for _ in range(n):
        t=time.perf_counter();fn();samples.append(time.perf_counter()-t)
    m=statistics.median(samples);out={"seconds":samples,"median":m,"target_seconds":budget,"target_met":m<=budget,"IQR":statistics.quantiles(samples,n=4,method="inclusive")[2]-statistics.quantiles(samples,n=4,method="inclusive")[0]}
    if m>budget:
        p=cProfile.Profile();p.runcall(fn);s=io.StringIO();pstats.Stats(p,stream=s).sort_stats("cumulative").print_stats(12);out["profile"]=s.getvalue()
    return out

def main():
    report={"cpu":cpu(),"logical_cores":os.cpu_count(),"platform":platform.platform(),"python":sys.version,"numpy":np.__version__,"workloads":{}}
    w=report["workloads"];f=FluidSpec();t=np.linspace(200,1500,100000);p=np.linspace(1000,30e6,100000)
    def ideal():
        b=ideal_tp(f,t,p);assert b.valid.all()
        assert np.allclose(b.values["h"]-b.values["u"],p*b.values["v"],rtol=1e-10,atol=1e-6)
    w["ideal_100000_Tp"]=measure(ideal,7,2.)
    fluid=FluidSpec("Water","HEOS",reference_id="provider-default")
    def real():
        a=[state(fluid,T=300+i*.02,p=1e5) for i in range(1000)]
        assert all(all(x["passed"] for x in s["residuals"]) for s in a)
    w["heos_1000_Tp"]=measure(real,7,5.)
    for n,steps,method,target in ((200,2000,"forward",5.),(1000,500,"backward",5.)):
        dt=2**-18 if method=="forward" else 2**-14
        def thermal():
            a=slab(1,1,n,1,1,1,300,{"kind":"dirichlet","T":400},{"kind":"adiabatic"},dt,(dt*np.arange(steps//100,steps+1,steps//100)).tolist(),method=method)
            assert a["steps"]==steps and all(x["passed"] for x in a["residuals"])
        w[method+"_slab"]=measure(thermal,7,target)
    ch=np.linspace(50,200,10000);cc=np.full(10000,125.);ua=np.full(10000,100.);th=np.full(10000,400.);tc=np.full(10000,300.)
    def duty():
        a=exchanger_duty(ch,cc,ua,th,tc);assert a.valid.all()
        assert np.allclose(a.values["heat_rate"],ch*(th-a.values["T_hot_out"]))
    w["exchanger_10000_duty_only"]=measure(duty,7,2.)
    result=run_experiment(template("otto"));assert result["qualified"]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"plot.png"
        def png():
            path.unlink(missing_ok=True)
            render_scene(result,SceneSpec(width=1920,height=1080),path)
            assert path.stat().st_size>1000
        w["png_1920x1080"]=measure(png,7,3.)
    if "--video" in sys.argv:
        from aetherthermo.render import video
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"qualification.mp4"
            def movie():
                path.unlink(missing_ok=True)
                path.with_suffix(".manifest.json").unlink(missing_ok=True)
                info=video(result,SceneSpec(width=1280,height=720),path,30,10)
                assert info["frames"]==300
            w["video_300_frames_1280x720"]=measure(movie,3,180.)
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
