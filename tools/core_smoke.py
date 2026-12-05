"""Prove the installed kernel needs neither studio extras nor network index."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import venv
def main():
    wheelhouse=Path(sys.argv[1]).resolve()
    wheel=next(wheelhouse.glob("aetherthermo-*.whl"))
    with tempfile.TemporaryDirectory(prefix="thermo kernel ") as d:
        root=Path(d);env=root/"core"
        venv.EnvBuilder(with_pip=True).create(env)
        python=env/("Scripts/python.exe" if sys.platform=="win32" else "bin/python")
        subprocess.run([str(python),"-m","pip","install","--no-index","--find-links",str(wheelhouse),str(wheel)],cwd=root,check=True)
        code="import sys; from aetherthermo.properties import state; from aetherthermo.contracts import FluidSpec; assert 'fastapi' not in sys.modules and 'matplotlib' not in sys.modules; assert state(FluidSpec('Water','IF97',reference_id='provider-default'),T=300.,p=3e6)['h']>0"
        subprocess.run([str(python),"-c",code],cwd=root,check=True)
        doctor=subprocess.check_output([str(python),"-m","aetherthermo.cli","doctor","--json"],cwd=root,text=True)
        assert json.loads(doctor)["real_fluid_ready"]
        assert not json.loads(doctor)["video_ready"]
if __name__=="__main__":main()
