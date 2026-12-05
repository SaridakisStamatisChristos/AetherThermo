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
    notices=root/"notices";notices.mkdir(exist_ok=True)
    for path in sorted(root.glob("*.whl")):
        with zipfile.ZipFile(path) as z:
            name=next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
            md=BytesParser().parsebytes(z.read(name))
            license_files=[n for n in z.namelist() if not n.endswith("/") and (".dist-info/licenses/" in n or Path(n).name.lower().startswith(("license","licence","copying","notice","copyright")))]
            license_hashes={}
            for i,n in enumerate(license_files):
                raw=z.read(n);h=hashlib.sha256(raw).hexdigest();license_hashes[n]=h
                (notices/(path.stem+"-"+str(i)+".txt")).write_bytes(raw)
            native=[n for n in z.namelist() if n.lower().endswith((".dll",".pyd",".so",".dylib")) or ".so." in n.lower()]
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        records.append(dict(name=md["Name"],version=md["Version"],wheel=path.name,sha256=sha,license_expression=md.get("License-Expression"),license=md.get("License"),license_classifiers=[v for v in md.get_all("Classifier",[]) if v.startswith("License ::")],license_files=license_files,license_sha256=license_hashes,native_files=native,requires_dist=md.get_all("Requires-Dist",[]),source_url="https://pypi.org/project/"+md["Name"]+"/"+md["Version"]+"/" if md["Name"]!="aetherthermo" else "https://github.com/SaridakisStamatisChristos/AetherThermo"))
        requirements.append(f'{md["Name"]}=={md["Version"]} --hash=sha256:{sha}')
    supplemental=[]
    for item in sorted((source/"third-party"/"coolprop").glob("*.txt")):
        raw=item.read_bytes();dest=notices/("source-"+item.name);dest.write_bytes(raw)
        supplemental.append({"file":dest.name,"sha256":hashlib.sha256(raw).hexdigest(),"source_registry":"third-party/coolprop/sources.json"})
    registry=source/"third-party"/"coolprop"/"sources.json"
    if registry.is_file():(notices/"source-registry.json").write_bytes(registry.read_bytes())
    (root/"requirements.lock").write_text("\n".join(requirements)+"\n",encoding="utf-8")
    (root/"manifest.json").write_text(json.dumps({"python":sys.version,"platform":platform.platform(),"machine":platform.machine(),"packages":records,"extras":a.extras,"supplemental_source_notices":supplemental,"license_scope":"wheel metadata, bundled notices and version-pinned source notices; not legal certification"},indent=2),encoding="utf-8")
if __name__=="__main__":main()
