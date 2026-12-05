"""Build and lock a platform-specific wheelhouse. No unverified index fallback."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import zipfile
from email.parser import BytesParser
def main():
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--extras",default="studio,test")
    a=p.parse_args()
    root=a.directory.resolve()
    root.mkdir(parents=True,exist_ok=True)
    if list(root.glob("*.whl")):raise SystemExit("use an empty wheelhouse to avoid mixing platform locks")
    source=Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable,"-m","pip","wheel","--only-binary=:all:","--wheel-dir",str(root),str(source)+"["+a.extras+"]"],check=True)
    records=[];requirements=[]
    for path in sorted(root.glob("*.whl")):
        with zipfile.ZipFile(path) as z:
            name=next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
            md=BytesParser().parsebytes(z.read(name))
            license_files=[n for n in z.namelist() if ".dist-info/licenses/" in n or n.endswith(".dist-info/LICENSE")]
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        records.append(dict(name=md["Name"],version=md["Version"],wheel=path.name,sha256=sha,license_expression=md.get("License-Expression"),license=md.get("License"),license_classifiers=[v for v in md.get_all("Classifier",[]) if v.startswith("License ::")],license_files=license_files))
        requirements.append(f'{md["Name"]}=={md["Version"]} --hash=sha256:{sha}')
    (root/"requirements.lock").write_text("\n".join(requirements)+"\n",encoding="utf-8")
    (root/"manifest.json").write_text(json.dumps({"python":sys.version,"platform":platform.platform(),"machine":platform.machine(),"packages":records},indent=2),encoding="utf-8")
if __name__=="__main__":main()
