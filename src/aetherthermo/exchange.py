"""Bounded portable array and table formats; explicit validity masks and units."""
import csv
import hashlib
import io
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile
import numpy as np
from .contracts import DomainError,canonical,digest
from .storage import atomic_write,contained,read_json
from .schema import validate

MAX_BYTES=64_000_000
NAME=re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,48}$")
UNITS={"T":"K","p":"Pa","h":"J/kg","u":"J/kg","s":"J/(kg K)","rho":"kg/m3","v":"m3/kg","cp":"J/(kg K)","cv":"J/(kg K)","Q":"1","times":"s","x":"m","edges":"m","heat":"J","storage":"J","boundary_inward_W":"W","temperatures":"K","resistances":"K/W","coordinate":"SI","heat_rate":"W","T_hot_out":"K","T_cold_out":"K","LMTD":"K","effectiveness":"1","NTU":"1","C_r":"1","heat_in":"J/kg","heat_out":"J/kg","net_work":"J/kg","efficiency":"1","COP":"1","flux":"W/m2","heat_flux":"W/m2","last_step_boundary_inward_W":"W","interface_plus_x_W":"W"}

def encode_arrays(arrays):
    out={};metadata={};total=0
    for name,pair in sorted(arrays.items()):
        if not NAME.fullmatch(name) or name.endswith("__valid"):raise DomainError("invalid array name")
        values,mask,unit=pair
        a=np.asarray(values);m=np.asarray(mask)
        if a.dtype.kind not in "iuf" or m.dtype.kind!="b" or a.shape!=m.shape or a.ndim>3 or not a.size:raise DomainError("invalid numeric array/mask")
        total+=a.size*9
        if total>MAX_BYTES:raise DomainError("array byte budget","RESOURCE_LIMIT")
        a=np.asarray(a,dtype="<f8")
        if not np.all(np.isfinite(a)) or np.any(a[~m]!=0):raise DomainError("nonfinite or noncanonical masked value")
        out[name]=a;out[name+"__valid"]=m
        metadata[name]={"shape":list(a.shape),"dtype":"float64","units":unit,"mask":name+"__valid"}
    if not out:raise DomainError("no numeric arrays")
    stream=io.BytesIO();np.savez(stream,**out)
    if stream.tell()>MAX_BYTES:raise DomainError("array archive budget","RESOURCE_LIMIT")
    return stream.getvalue(),metadata

def decode_arrays(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise DomainError("archive size limit","RESOURCE_LIMIT")
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist();names=[x.filename for x in infos]
            if len(names)!=len(set(names)) or len(names)>100 or sum(x.file_size for x in infos)>MAX_BYTES:raise DomainError("archive member budget")
            for item in infos:
                if not item.filename.endswith(".npy") or not NAME.fullmatch(item.filename[:-4]):raise DomainError("invalid archive member")
                # Inspect shape/dtype before allowing NumPy to allocate.
                with z.open(item) as s:
                    ver=np.lib.format.read_magic(s)
                    if ver==(1,0):shape,order,dtype=np.lib.format.read_array_header_1_0(s,max_header_size=10000)
                    elif ver==(2,0):shape,order,dtype=np.lib.format.read_array_header_2_0(s,max_header_size=10000)
                    else:raise DomainError("unsupported array header")
                    if dtype.kind not in "fb" or (dtype.kind=="f" and dtype.itemsize!=8) or len(shape)>3 or math.prod(shape)*dtype.itemsize!=item.file_size-s.tell():raise DomainError("invalid array header")
        with np.load(path,allow_pickle=False) as data:
            names=set(data.files);out={}
            for n in names:
                if n.endswith("__valid"):continue
                if n+"__valid" not in names:raise DomainError("missing validity mask")
                a=data[n];m=data[n+"__valid"]
                if a.dtype.kind!="f" or m.dtype.kind!="b" or a.shape!=m.shape or not np.all(np.isfinite(a)) or np.any(a[~m]!=0):raise DomainError("invalid array payload")
                out[n]=(a,m)
            if set(names)!={k for n in out for k in (n,n+"__valid")}:raise DomainError("orphan array mask")
            return out
    except (ValueError,OSError,zipfile.BadZipFile,EOFError) as exc:
        if isinstance(exc,DomainError):raise
        raise DomainError("invalid numeric archive") from exc

def arrays_from_result(result):
    v=result.get("values") or {};kind=result["model_id"];out={}
    if not v:return out
    def add(n,data,unit=None):
        a=np.asarray(data,dtype=float);out[n]=(a,np.ones(a.shape,dtype=bool),unit or UNITS.get(n,"1"))
    def rows(group,prefix=""):
        for n in ("T","p","h","u","s","rho","v","cp","cv","Q"):
            data=[r["state"].get(n) if r["valid"] else None for r in group]
            out[prefix+n]=([0. if x is None else x for x in data],[x is not None for x in data],UNITS[n])
        axis=result["input"]["parameters"].get("axis")
        coordinate_unit=UNITS.get(axis,"K" if kind=="saturation" else "1")
        add(prefix+"coordinate",[r["coordinate"] for r in group],coordinate_unit)
    if kind=="sweep" and "rows" in v:rows(v["rows"])
    elif kind=="saturation" and "liquid" in v:
        rows(v["liquid"]["rows"],"liquid_");rows(v["vapor"]["rows"],"vapor_")
    elif "states" in v or kind=="state" or kind=="steady_component" and "inlet" in v:
        states=v.get("states",[v] if kind=="state" else [v["inlet"],v["outlet"]] if kind=="steady_component" else [])
        rows([{"coordinate":i+1,"valid":True,"state":s} for i,s in enumerate(states)])
        for n in ("heat_in","heat_out","net_work","efficiency","COP"):
            if type(v.get(n)) in (int,float):add(n,[v[n]],UNITS[n])
    else:
        for n in ("times","T","x","edges","heat","storage","boundary_inward_W","last_step_boundary_inward_W","interface_plus_x_W","temperatures","resistances","heat_flux"):
            if n in v and np.asarray(v[n]).size:
                if n=="temperatures" and any(x is None for x in v[n]):out[n]=([0. if x is None else x for x in v[n]],[x is not None for x in v[n]],"K")
                else:add(n,v[n])
    if kind=="exchanger" and "profile" in v:
        for n in ("coordinate","hot_K","cold_K"):add("profile_"+n,v["profile"][n],"1" if n=="coordinate" else "K")
    # Extensive closed-system energy, specific flow energy, and power are distinct.
    if kind in ("closed_process","steady_component"):
        basis="J" if kind=="closed_process" else "J/kg"
        for n in ("heat","work"):
            if n in v:add(n,[v[n]],basis)
        for n,unit in (("delta_u","J"),("delta_s","J/K"),("mass_kg","kg"),("approximation_delta_h","J/kg")):
            if n in v and v[n] is not None:add(n,[v[n]],unit)
        for n,x in v.get("specific",{}).items():
            if type(x) in (int,float):add("specific_"+n,[x],"J/(kg K)" if n=="delta_s" else "J/kg")
    for n,x in (v.get("rates") or {}).items():
        if type(x) in (int,float):add(n,[x],"kg/s" if n=="mass_flow_kg_s" else "W")
    for n,x in v.items():
        if n not in out and n in UNITS:
            if type(x) in (float,int):add(n,[x],UNITS[n])
            elif x is None:out[n]=([0.],[False],UNITS[n])
    return out

def csv_from_arrays(arrays):
    # Long form is unambiguous across arrays of differing shape.
    s=io.StringIO(newline="");w=csv.writer(s,lineterminator="\n")
    w.writerow(["quantity","index","value","valid","units"])
    for n,(data,mask,unit) in sorted(arrays.items()):
        a=np.asarray(data,dtype=float);m=np.asarray(mask)
        for idx in np.ndindex(a.shape):
            w.writerow([n,":".join(map(str,idx)),format(a[idx],".17g") if m[idx] else "",int(m[idx]),unit])
    return s.getvalue().encode("utf-8")

def validate_media_record(result,name,record):
    """Check media identity and complete animation clock against frozen data."""
    validate("scene",record["scene"])
    if record.get("result_sha256")!=digest(result) or record.get("scene_sha256")!=digest(record["scene"]):
        raise DomainError("media provenance mismatch")
    if name.endswith(".mp4"):
        frames=record.get("frames");fps=record.get("fps")
        if type(frames) is not int or not 1<=frames<=360 or type(fps) is not int or not 1<=fps<=60:raise DomainError("invalid animation clock")
        v=result.get("values") or {}
        size=len(v.get("path",v.get("legs",v.get("times",[]))))
        mapping=record.get("frame_map",[]);indices=record.get("source_indices",[])
        if not size or len(mapping)!=frames or len(indices)!=frames:raise DomainError("invalid frame inventory")
        for i,(entry,j) in enumerate(zip(mapping,indices)):
            if type(j) is not int or not 0<=j<size or entry.get("index")!=i or entry.get("source_index")!=j or entry.get("presentation_s")!=i/fps or not re.fullmatch(r"[a-f0-9]{64}",entry.get("sha256","")):raise DomainError("invalid frame identity")
            if entry.get("source_time_s")!=(v["times"][j] if "times" in v else None):raise DomainError("frame physical time mismatch")
            fraction=entry.get("reveal_fraction")
            if "legs" in v:
                if type(fraction) not in (int,float) or not 0<=fraction<=1:raise DomainError("invalid reveal fraction")
            elif fraction is not None:raise DomainError("unexpected reveal fraction")
        if indices!=sorted(indices) or indices[0]!=0 or (frames>1 and indices[-1]!=size-1):raise DomainError("invalid timeline ordering")
        probe=record.get("probe",{})
        try:
            if int(probe["nb_read_frames"])!=frames or probe["codec_name"]!="h264" or int(probe["width"])!=record["scene"]["width"] or int(probe["height"])!=record["scene"]["height"] or abs(float(probe["duration"])-frames/fps)>1/fps:raise DomainError("video probe mismatch")
        except (KeyError,ValueError,TypeError) as exc:raise DomainError("invalid video probe") from exc
    elif record.get("format")!=Path(name).suffix[1:]:raise DomainError("still format mismatch")

def export_result(result,target,*,format="bundle",media=None):
    validate("result",result)
    target=Path(target)
    arrays=arrays_from_result(result)
    if media and format!="bundle":raise DomainError("media requires bundle format")
    if format=="json":
        atomic_write(target,canonical(result));return {"sha256":digest(result)}
    if format in ("csv","npz"):
        if not arrays:raise DomainError("no computed data")
        data,meta=encode_arrays(arrays)
        raw=data if format=="npz" else csv_from_arrays(arrays)
        atomic_write(target,raw)
        return {"sha256":hashlib.sha256(raw).hexdigest(),"arrays":meta,"input_sha256":result["input_sha256"]}
    if format!="bundle":raise DomainError("unsupported export format")
    if target.exists():raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".thermo-bundle-",dir=target.parent))
    try:
        files={"result.json":canonical(result)}
        metadata={}
        if arrays:
            files["arrays.npz"],metadata=encode_arrays(arrays)
            files["table.csv"]=csv_from_arrays(arrays)
        hashes={}
        for name,data in files.items():
            if len(data)>MAX_BYTES:raise DomainError("artifact budget","RESOURCE_LIMIT")
            atomic_write(stage/name,data);hashes[name]=hashlib.sha256(data).hexdigest()
        assets={}
        if media:
            if not isinstance(media,dict) or len(media)>8:raise DomainError("media inventory limit")
            for name,entry in media.items():
                if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}\.(svg|png|mp4)",name):raise DomainError("invalid media name")
                source=Path(entry["path"]);record=entry["manifest"]
                raw=source.read_bytes() if source.stat().st_size<=MAX_BYTES else None
                if raw is None:raise DomainError("media budget","RESOURCE_LIMIT")
                sha=hashlib.sha256(raw).hexdigest()
                if record.get("sha256")!=sha or record.get("result_sha256")!=digest(result) or record.get("scene_sha256")!=digest(record.get("scene")):raise DomainError("media provenance mismatch")
                validate_media_record(result,name,record)
                if source.suffix.lower()!=Path(name).suffix:raise DomainError("media extension mismatch")
                dest="media/"+name;atomic_write(stage/dest,raw);hashes[dest]=sha;assets[dest]=record
        manifest={"schema_version":"1.0","format":"aetherthermo.exchange","files":hashes,"arrays":metadata,"input_sha256":result["input_sha256"],"model_id":result["model_id"],"native_adapters":"unverified","media":assets}
        atomic_write(stage/"manifest.json",canonical(manifest))
        if target.exists():raise FileExistsError(target)
        os.rename(stage,target)
        return manifest
    finally:
        if stage.exists():shutil.rmtree(stage)

def verify_result(root):
    m=read_json(contained(root,"manifest.json"))
    validate("exchange",m)
    names=set(m.get("files",{}));media=m.get("media",{})
    if names-set(media) not in ({"result.json"},{"result.json","arrays.npz","table.csv"}) or not set(media)<=names:raise DomainError("invalid bundle inventory")
    if sum(contained(root,n).stat().st_size for n in names)>8*MAX_BYTES:raise DomainError("bundle size limit","RESOURCE_LIMIT")
    for name,expected in m["files"].items():
        p=contained(root,name)
        if p.stat().st_size>MAX_BYTES or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise DomainError("artifact hash mismatch")
    result=validate("result",read_json(contained(root,"result.json")))
    if digest(result["input"])!=m["input_sha256"] or result["input_sha256"]!=m["input_sha256"] or result["model_id"]!=m["model_id"]:raise DomainError("input identity mismatch")
    if digest({"input":result["input"],"policy":result["numerics"],"versions":result["backend_versions"]})!=result["fingerprint"]:raise DomainError("run fingerprint mismatch")
    for name,record in media.items():
        if record.get("sha256")!=m["files"][name] or record.get("result_sha256")!=digest(result) or record.get("scene_sha256")!=digest(record.get("scene")):raise DomainError("media provenance mismatch")
        validate_media_record(result,name,record)
    expected=arrays_from_result(result)
    if bool(expected)!=("arrays.npz" in names) or set(m["arrays"])!=set(expected):raise DomainError("required array inventory missing or unexpected")
    if "arrays.npz" in names:
        found=decode_arrays(contained(root,"arrays.npz"))
        if set(found)!=set(expected):raise DomainError("array inventory differs")
        for n,(a,mask) in found.items():
            v,mk,unit=expected[n]
            if not np.array_equal(a,v) or not np.array_equal(mask,mk):raise DomainError("array values differ from canonical result")
            md=m["arrays"][n]
            if md["units"]!=unit or md["shape"]!=list(a.shape) or md["dtype"]!="float64" or md["mask"]!=n+"__valid":raise DomainError("array metadata mismatch")
        if contained(root,"table.csv").read_bytes()!=csv_from_arrays(expected):raise DomainError("table differs from canonical result")
    return result

def neutral_exchange(result,consumer):
    if consumer not in ("Grid","MathStudio","Scholar","Physics","Fluid"):raise DomainError("unknown consumer")
    validate("result",result)
    arrays=arrays_from_result(result)
    tables={}
    for name,(values,mask,unit) in arrays.items():
        tables[name]={"values":np.asarray(values).tolist(),"valid":np.asarray(mask).tolist(),"unit":unit}
    v=result.get("values") or {}
    if consumer=="Grid":
        payload={"parameters":result["input"]["parameters"],"quantities":tables}
    elif consumer=="MathStudio":
        payload={"plot_samples":tables,"model":result["model_id"]}
    elif consumer=="Scholar":
        payload={"sources":result["input"].get("sources",[]),"diagnostics":result["diagnostics"],"numerics":result["numerics"],"backend_versions":result["backend_versions"],"result_sha256":digest(result)}
    else:
        payload={"property_request":result["input"]["parameters"] if result["model_id"] in ("state","sweep","saturation") else None,"thermal_boundary":{k:x for k,x in result["input"]["parameters"].items() if k in ("left","right","T_left","T_right","T_inf","h","k")},"quantities":tables}
    return {"schema_version":"1.0","consumer":consumer,"native_adapter":"unverified","pressure_basis":"absolute","units_system":"SI","payload":payload,"result":result,"result_sha256":digest(result)}

def verify_neutral(packet):
    """Validate a neutral consumer packet against independently retained run data."""
    validate("neutral-exchange",packet)
    result=validate("result",packet["result"])
    if digest(result["input"])!=result["input_sha256"] or digest({"input":result["input"],"policy":result["numerics"],"versions":result["backend_versions"]})!=result["fingerprint"]:
        raise DomainError("neutral run identity mismatch")
    expected=neutral_exchange(result,packet["consumer"])
    if canonical(expected)!=canonical(packet):raise DomainError("neutral packet payload, units, masks or identity mismatch")
    return result
