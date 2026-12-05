"""Raw timings only; no claimed speedup. Run from installed environment."""
import json
import platform
import statistics
import time
import sys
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
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
