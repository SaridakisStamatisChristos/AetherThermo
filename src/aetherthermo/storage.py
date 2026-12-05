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
    if path.stat().st_size>48_000_000:raise DomainError("JSON too large","RESOURCE_LIMIT")
    return strict_loads(path.read_bytes(),max_bytes=48_000_000)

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
        from .schema import validate
        validate("project",data)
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
    from .exchange import export_result
    return export_result(result,target,format=format)

def verify_bundle(root):
    from .exchange import verify_result
    return verify_result(root)

def recovery_inventory(root):
    """Inspect known recovery artifacts without deleting or modifying any bytes."""
    from .schema import validate
    root=Path(root)
    records=[]
    for name in ("project.json","project.previous.json"):
        path=contained(root,name)
        if not path.exists():continue
        try:
            data=validate("project",read_json(path))
            records.append({"path":name,"valid":True,"revision":data["revision"],"sha256":digest(data)})
        except (DomainError,ValueError,OSError) as exc:records.append({"path":name,"valid":False,"reason":str(exc)[:200]})
    for path in sorted(root.glob(".thermo-*"))[:256]:
        if path.is_file() and not path.is_symlink():records.append({"path":path.name,"valid":None,"kind":"uncommitted temporary file"})
    return records

def recover_project(root,target):
    """Copy the validated last checkpoint into a new workspace, preserving original data."""
    from .schema import validate
    root=Path(root);target=Path(target)
    if target.exists():raise DomainError("recovery requires a new destination","CONFLICT")
    data=validate("project",read_json(contained(root,"project.previous.json")))
    exp=Experiment.from_dict(data["experiment"])
    target.mkdir(parents=True,exist_ok=False)
    result=save_project(target,exp)
    record={"source_revision":data["revision"],"source_sha256":digest(data),"recovered_revision":result["revision"]}
    atomic_write(target/"recovery.json",canonical(record))
    return record
