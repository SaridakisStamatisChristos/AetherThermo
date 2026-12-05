"""Local atomic persistence, revision checks and hash-verified bundles."""
import os
import hashlib
import tempfile
from pathlib import Path
from contextlib import contextmanager
from .contracts import canonical,strict_loads,digest,DomainError
from .sdk import Experiment

def atomic_write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".thermo-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def read_json(path):
    path=Path(path)
    if path.stat().st_size>8_000_000:raise DomainError("JSON too large","RESOURCE_LIMIT")
    return strict_loads(path.read_bytes())

@contextmanager
def lock(path):
    path=Path(path)
    try:fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError as exc:raise DomainError("workspace locked; inspect stale lock before recovery","CONFLICT") from exc
    try:
        os.write(fd,str(os.getpid()).encode());os.close(fd);yield
    finally:path.unlink(missing_ok=True)

def save_project(root,experiment,expected_revision=-1):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    target=root/"project.json"
    if target.is_symlink():raise DomainError("symlink project rejected")
    with lock(root/".project.lock"):
        old=read_json(target) if target.exists() else None
        rev=old["revision"] if old else -1
        if rev!=expected_revision:raise DomainError("stale revision","CONFLICT")
        exp=experiment if isinstance(experiment,Experiment) else Experiment.from_dict(experiment)
        data={"schema_version":"1.0","revision":rev+1,"experiment":exp.to_dict()}
        if old is not None:atomic_write(root/"project.previous.json",canonical(old))
        atomic_write(target,canonical(data))
    return data

def load_project(path):
    path=Path(path)
    data=read_json(path/"project.json" if path.is_dir() else path)
    if "experiment" in data:
        if data.get("schema_version")!="1.0":raise DomainError("unsupported project schema")
        data=data["experiment"]
    return Experiment.from_dict(data)

def contained(root,name):
    root=Path(root).resolve()
    p=Path(name)
    if p.is_absolute() or ".." in p.parts:raise DomainError("unsafe relative path")
    candidate=root/p
    if not candidate.resolve().is_relative_to(root):raise DomainError("path escape")
    if any((root.joinpath(*p.parts[:i])).is_symlink() for i in range(1,len(p.parts)+1)):raise DomainError("symlink forbidden")
    return candidate

def export_bundle(result,target,*,format="bundle"):
    target=Path(target)
    if format=="json":
        atomic_write(target,canonical(result));return {"sha256":digest(result)}
    if format!="bundle":raise DomainError("unsupported export format")
    target.mkdir(parents=True,exist_ok=False)
    data=canonical(result)
    atomic_write(target/"result.json",data)
    manifest={"schema_version":"1.0","format":"aetherthermo.exchange","files":{"result.json":hashlib.sha256(data).hexdigest()},
              "input_sha256":result["input_sha256"],"model_id":result["model_id"]}
    atomic_write(target/"manifest.json",canonical(manifest))
    return manifest

def verify_bundle(root):
    m=read_json(contained(root,"manifest.json"))
    if m.get("schema_version")!="1.0" or m.get("format")!="aetherthermo.exchange" or set(m.get("files",{}))!={"result.json"}:raise DomainError("invalid bundle schema")
    for name,expected in m["files"].items():
        p=contained(root,name)
        if p.stat().st_size>8_000_000 or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise DomainError("artifact hash mismatch")
    result=read_json(contained(root,"result.json"))
    if digest(result["input"])!=m["input_sha256"] or result["input_sha256"]!=m["input_sha256"]:raise DomainError("input identity mismatch")
    return result
