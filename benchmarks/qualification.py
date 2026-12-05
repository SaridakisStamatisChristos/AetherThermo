"""Handoff-sized workloads; budgets are targets, not claims about runner hardware."""
import json,platform,sys,os,statistics,time,subprocess,tempfile,cProfile,pstats,io,math,contextlib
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
    out["p95_seconds"]=float(np.quantile(samples,.95)) if n>=7 else None
    if m>budget:
        p=cProfile.Profile();p.runcall(fn);s=io.StringIO();pstats.Stats(p,stream=s).sort_stats("cumulative").print_stats(12);out["profile"]=s.getvalue()
    return out

def peak_rss():
    if sys.platform=="win32":
        import ctypes
        from ctypes import wintypes
        class Memory(ctypes.Structure):
            _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
        m=Memory();m.cb=ctypes.sizeof(m)
        get=ctypes.windll.psapi.GetProcessMemoryInfo;get.argtypes=[wintypes.HANDLE,ctypes.POINTER(Memory),wintypes.DWORD];get.restype=wintypes.BOOL
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        if not get(current(),ctypes.byref(m),m.cb):raise OSError("GetProcessMemoryInfo failed")
        return {"bytes":m.PeakWorkingSetSize,"method":"Windows isolated workload process peak working set; includes Python, imports and warmup; excludes child processes"}
    import resource
    return {"bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024),"method":"getrusage RUSAGE_SELF peak RSS; isolated workload process including Python, imports and warmup; excludes child processes"}

@contextlib.contextmanager
def workload(name):
    if name=="ideal_100000_Tp":
        f=FluidSpec();t=np.linspace(200,1500,100000);p=np.linspace(1000,30e6,100000)
        def run():
            b=ideal_tp(f,t,p);assert b.valid.all()
            assert np.allclose(b.values["h"]-b.values["u"],p*b.values["v"],rtol=1e-10,atol=1e-6)
        yield run,7,2.
    elif name in ("heos_1000_Tp","direct_heos_1000_Tp","provider_equivalence"):
        from CoolProp.CoolProp import PropsSI,PhaseSI
        fluid=FluidSpec("Water","HEOS",reference_id="provider-default")
        temperatures=[300+i*.02 for i in range(1000)]
        keys={"T":"T","p":"P","rho":"Dmass","h":"Hmass","u":"Umass","s":"Smass","cp":"Cpmass","cv":"Cvmass"}
        def direct():
            out=[]
            for t in temperatures:
                args=("T",t,"P",1e5,"HEOS::Water")
                row={k:float(PropsSI(v,*args)) for k,v in keys.items()}
                row["v"]=1/row["rho"];row["phase"]=PhaseSI(*args)
                q=PropsSI("Q",*args);row["Q"]=q if 0<=q<=1 else None
                assert abs(row["h"]-row["u"]-row["p"]*row["v"])<=1e-6+1e-6*(abs(row["h"])+abs(row["u"])+row["p"]*row["v"])
                out.append(row)
            return out
        def wrapped():
            rows=[state(fluid,T=t,p=1e5) for t in temperatures]
            assert all(all(x["passed"] for x in s["residuals"]) for s in rows)
            return rows
        # Both paths evaluate the same input pairs and physical outputs, not enthalpy alone.
        def equivalence():
            a,b=direct(),wrapped()
            for x,y in zip(a,b):
                assert x["phase"]==y["phase"] and x["Q"]==y["Q"]
                assert np.allclose([x[k] for k in (*keys,"v")],[y[k] for k in (*keys,"v")],rtol=1e-10,atol=1e-6)
        yield (equivalence if name=="provider_equivalence" else direct if name.startswith("direct") else wrapped),7,5.
    elif name in ("forward_slab","backward_slab"):
        n,steps,method=(200,2000,"forward") if name=="forward_slab" else (1000,500,"backward")
        dt=2**-18 if method=="forward" else 2**-14
        def run():
            a=slab(1,1,n,1,1,1,300,{"kind":"dirichlet","T":400},{"kind":"adiabatic"},dt,(dt*np.arange(steps//100,steps+1,steps//100)).tolist(),method=method)
            assert a["steps"]==steps and all(x["passed"] for x in a["residuals"])
        yield run,7,5.
    elif name=="exchanger_10000_duty_only":
        ch=np.linspace(50,200,10000);cc=np.full(10000,125.);ua=np.full(10000,100.);th=np.full(10000,400.);tc=np.full(10000,300.)
        def run():
            a=exchanger_duty(ch,cc,ua,th,tc);assert a.valid.all()
            assert np.allclose(a.values["heat_rate"],ch*(th-a.values["T_hot_out"]))
        yield run,7,2.
    elif name in ("png_1920x1080","video_300_frames_1280x720"):
        result=run_experiment(template("otto"));assert result["qualified"]
        with tempfile.TemporaryDirectory() as d:
            if name.startswith("png"):
                path=Path(d)/"plot.png"
                def run():
                    path.unlink(missing_ok=True)
                    render_scene(result,SceneSpec(width=1920,height=1080),path)
                    assert path.stat().st_size>1000
                yield run,7,3.
            else:
                from aetherthermo.render import video
                path=Path(d)/"qualification.mp4"
                def run():
                    path.unlink(missing_ok=True);path.with_suffix(".manifest.json").unlink(missing_ok=True)
                    info=video(result,SceneSpec(width=1280,height=720),path,30,10)
                    assert info["frames"]==300
                yield run,3,180.
    else:raise ValueError("unknown workload")

def main():
    if "--workload" in sys.argv:
        name=sys.argv[sys.argv.index("--workload")+1]
        with workload(name) as (fn,n,budget):
            # A fresh process per workload prevents a prior larger workload contaminating peak RSS.
            report=measure(fn,n,budget)
            report["peak_rss"]=peak_rss()
        print(json.dumps(report,indent=2));return
    report={"cpu":cpu(),"logical_cores":os.cpu_count(),"platform":platform.platform(),"python":sys.version,"numpy":np.__version__,"workloads":{},
            "direct_provider_scope":"1000 identical T,p pairs; T,p,rho,v,h,u,s,cp,cv,Q,phase agree; direct baseline checks enthalpy closure, wrapper additionally stores provenance and per-input residuals. No total-work speedup claimed.",
            "memory_scope":"Per isolated process high-water mark including imports and warmup; external encoder memory excluded."}
    names=["ideal_100000_Tp","heos_1000_Tp","direct_heos_1000_Tp","forward_slab","backward_slab","exchanger_10000_duty_only","png_1920x1080"]
    if "--video" in sys.argv:names.append("video_300_frames_1280x720")
    with workload("provider_equivalence") as (check,_,__):check()
    report["provider_equivalence_passed"]=True
    for name in names:
        raw=subprocess.check_output([sys.executable,str(Path(__file__).resolve()),"--workload",name],text=True,timeout=900)
        report["workloads"][name]=json.loads(raw)
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
