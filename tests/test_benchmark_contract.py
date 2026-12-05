import json
import subprocess
import sys
from pathlib import Path

def test_isolated_benchmark_worker():
    path=Path(__file__).resolve().parents[1]/"benchmarks"/"qualification.py"
    raw=subprocess.check_output([sys.executable,str(path),"--workload","ideal_100000_Tp"],text=True,timeout=60)
    data=json.loads(raw)
    assert len(data["seconds"])==7 and data["p95_seconds"]>=data["median"]>0
    assert data["peak_rss"]["bytes"]>0 and "process" in data["peak_rss"]["method"]
    assert data["sampled_process_tree_peak_rss"]["bytes"]>0 and data["sampled_process_tree_peak_rss"]["samples"]>0
