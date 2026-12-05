"""Raw timings only; no claimed speedup. Run from installed environment."""
import json
import platform
import statistics
import time
import sys
import os
import tempfile
import subprocess
from pathlib import Path
from aetherthermo.examples import template,TEMPLATES
from aetherthermo.sdk import run_experiment
def main():
    report={"python":sys.version,"machine":platform.machine(),"processor":platform.processor(),"platform":platform.platform(),"workloads":{}}
    report["replay"]={}
    for name in TEMPLATES:
        exp=template(name)
        warm=run_experiment(exp)
        if not warm["qualified"]:raise RuntimeError((name,warm["status"],warm["diagnostics"]))
        samples=[]
        for _ in range(7):
            t=time.perf_counter();res=run_experiment(exp);samples.append(time.perf_counter()-t)
            if not res["qualified"] or res["values"]!=warm["values"]:raise RuntimeError("benchmark semantic mismatch")
        quartiles=statistics.quantiles(samples,n=4,method="inclusive")
        report["replay"][name]={"qualified":warm["qualified"],"status":warm["status"],"input_sha256":warm["input_sha256"],"identical_values_all_repeats":True}
        report["workloads"][name]={"raw_seconds":samples,"median":statistics.median(samples),"IQR":quartiles[2]-quartiles[0],"input_sha256":warm["input_sha256"],"versions":warm["backend_versions"]}
    try:
        import resource
        report["peak_rss"]={"value":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"unit":"KiB on Linux","method":"process maximum RSS; not per workload"}
    except ImportError:
        report["peak_rss"]={"value":None,"method":"resource unavailable on this platform; no inferred measurement"}
    # Direct provider comparison only on identical scalar output semantics.
    from CoolProp.CoolProp import PropsSI
    from aetherthermo.properties import state
    from aetherthermo.contracts import FluidSpec
    f=FluidSpec("Water","HEOS",reference_id="provider-default")
    temperatures=[320.+.1*i for i in range(100)]
    def direct():
        return [PropsSI("Hmass","T",t,"P",1e5,"HEOS::Water") for t in temperatures]
    def wrapper():
        return [state(f,T=t,p=1e5)["h"] for t in temperatures]
    import numpy as np
    if not np.allclose(direct(),wrapper(),rtol=1e-10,atol=1e-6):raise RuntimeError("baseline output mismatch")
    report["direct_provider_comparison"]={"scope":"100 enthalpy outputs; wrapper also calculates full states and checks residuals, not an equivalent total-work speedup claim"}
    for label,fn in (("direct_enthalpy_only",direct),("full_wrapper",wrapper)):
        samples=[]
        for _ in range(7):
            t=time.perf_counter();fn();samples.append(time.perf_counter()-t)
        report["direct_provider_comparison"][label]={"raw_seconds":samples,"median":statistics.median(samples),"IQR":statistics.quantiles(samples,n=4,method="inclusive")[2]-statistics.quantiles(samples,n=4,method="inclusive")[0]}
    from aetherthermo.render import render_scene,SceneSpec
    with tempfile.TemporaryDirectory() as d:
        result=run_experiment(template("otto"));scene=SceneSpec(width=1600,height=900)
        render_scene(result,scene,Path(d)/"plot.png")
        samples=[]
        for i in range(7):
            t=time.perf_counter();render_scene(result,scene,Path(d)/f"plot{i}.png");samples.append(time.perf_counter()-t)
        report["render_png"]={"raw_seconds":samples,"median":statistics.median(samples),"dimensions":[1600,900]}
    t=time.perf_counter()
    subprocess.run([sys.executable,"-c","import aetherthermo"],check=True)
    report["cold_process_import_seconds"]=time.perf_counter()-t
    if sys.platform=="win32":
        import ctypes
        from ctypes import wintypes
        class Memory(ctypes.Structure):
            _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(key,ctypes.c_size_t) for key in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
        m=Memory();m.cb=ctypes.sizeof(m)
        get=ctypes.windll.psapi.GetProcessMemoryInfo;get.argtypes=[wintypes.HANDLE,ctypes.POINTER(Memory),wintypes.DWORD];get.restype=wintypes.BOOL
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        if not get(current(),ctypes.byref(m),m.cb):raise OSError("GetProcessMemoryInfo failed")
        report["peak_rss"]={"value":m.PeakWorkingSetSize,"unit":"bytes","method":"Windows process peak working set"}
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
