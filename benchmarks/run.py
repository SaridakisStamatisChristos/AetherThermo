"""Raw timings only; no claimed speedup. Run from installed environment."""
import json
import platform
import statistics
import time
import sys
from aetherthermo.examples import template
from aetherthermo.sdk import run_experiment
def main():
    report={"python":sys.version,"machine":platform.machine(),"processor":platform.processor(),"platform":platform.platform(),"workloads":{}}
    for name in ("ideal-state","water-if97","water-dome","otto","rankine","refrigeration","slab-sine","counterflow-exchanger"):
        exp=template(name)
        warm=run_experiment(exp)
        if not warm["qualified"]:raise RuntimeError((name,warm["status"],warm["diagnostics"]))
        samples=[]
        for _ in range(7):
            t=time.perf_counter();res=run_experiment(exp);samples.append(time.perf_counter()-t)
            if not res["qualified"] or res["values"]!=warm["values"]:raise RuntimeError("benchmark semantic mismatch")
        quartiles=statistics.quantiles(samples,n=4,method="inclusive")
        report["workloads"][name]={"raw_seconds":samples,"median":statistics.median(samples),"IQR":quartiles[2]-quartiles[0],"input_sha256":warm["input_sha256"],"versions":warm["backend_versions"]}
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
