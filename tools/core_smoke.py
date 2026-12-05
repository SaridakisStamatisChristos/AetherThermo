"""Install the exact locked core from a fresh local environment, optionally studio."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import statistics
import venv

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("wheelhouse",type=Path)
    parser.add_argument("--studio",action="store_true")
    parser.add_argument("--benchmark",type=Path)
    args=parser.parse_args()
    wheelhouse=args.wheelhouse.resolve()
    manifest=json.loads((wheelhouse/"manifest.json").read_text(encoding="utf-8"))
    by_name={r["name"].lower().replace("_","-"):r for r in manifest["packages"]}
    for r in by_name.values():
        path=wheelhouse/r["wheel"]
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==r["sha256"]
    wheel=next(wheelhouse.glob("aetherthermo-*.whl"))
    with tempfile.TemporaryDirectory(prefix="thermo kernel ") as d:
        root=Path(d);env=root/"core"
        venv.EnvBuilder(with_pip=True).create(env)
        python=env/("Scripts/python.exe" if sys.platform=="win32" else "bin/python")
        base=[str(python),"-m","pip","install","--no-index","--find-links",str(wheelhouse)]
        if args.studio:lock=wheelhouse/"requirements.lock"
        else:
            report=root/"plan.json"
            subprocess.run(base+["--dry-run","--ignore-installed","--report",str(report),str(wheel)],cwd=root,check=True)
            selected=json.loads(report.read_text(encoding="utf-8"))["install"]
            lines=[]
            for item in selected:
                md=item["metadata"];r=by_name[md["name"].lower().replace("_","-")]
                assert md["version"]==r["version"]
                lines.append(r["name"]+"=="+r["version"]+" --hash=sha256:"+r["sha256"])
            lock=root/"core.lock";lock.write_text("\n".join(lines)+"\n",encoding="utf-8")
        subprocess.run(base+["--require-hashes","-r",str(lock)],cwd=root,check=True)
        code="""import sys,importlib.util
from aetherthermo.properties import state
from aetherthermo.contracts import FluidSpec
from aetherthermo.sdk import run_experiment
from aetherthermo.examples import template
assert 'fastapi' not in sys.modules and 'matplotlib' not in sys.modules
assert state(FluidSpec('Water','IF97',reference_id='provider-default'),T=300.,p=3e6)['h']>0
assert state(FluidSpec(),T=300.,p=1e5)['h']==86100
assert run_experiment(template('rankine'))['qualified']
"""
        if args.studio:
            code+="""
from pathlib import Path
from aetherthermo.render import render_scene,SceneSpec
result=run_experiment(template('otto'))
for ext in ('png','svg'):
    path=Path('offline.'+ext)
    render_scene(result,SceneSpec(),path)
    assert path.stat().st_size>1000
"""
        else:code+="assert importlib.util.find_spec('fastapi') is None and importlib.util.find_spec('matplotlib') is None\n"
        subprocess.run([str(python),"-c",code],cwd=root,check=True)
        command=[str(python),"-m","aetherthermo.cli","doctor","--json"]
        def doctor():
            t=time.perf_counter();raw=subprocess.check_output(command,cwd=root,text=True);elapsed=time.perf_counter()-t
            data=json.loads(raw);assert data["real_fluid_ready"]
            if not args.studio:assert not data["video_ready"]
            return elapsed
        doctor();doctor()
        if args.benchmark:
            samples=[doctor() for _ in range(7)]
            payload={"raw_seconds":samples,"median":statistics.median(samples),"IQR":statistics.quantiles(samples,n=4,method="inclusive")[2]-statistics.quantiles(samples,n=4,method="inclusive")[0],"p95_seconds":statistics.quantiles(samples,n=20,method="inclusive")[-1],"target_seconds":4.,"target_met":statistics.median(samples)<=4.,"scope":"fresh interpreter with core-only installed wheels; two warmups, filesystem cache not flushed"}
            args.benchmark.resolve().write_text(json.dumps(payload,indent=2),encoding="utf-8")
if __name__=="__main__":main()
