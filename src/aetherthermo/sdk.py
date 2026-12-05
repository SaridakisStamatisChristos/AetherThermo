"""Headless experiment facade. All interfaces use the same numerical authority."""
from dataclasses import dataclass, field, asdict
from importlib.metadata import version, PackageNotFoundError
from types import MappingProxyType
from collections.abc import Mapping
import inspect
import math
import shutil
import sys
import time
import uuid
import platform
from .contracts import ACTIVE_POLICY, ACTIVE_CANCEL
from .contracts import FluidSpec, StateRequest, NumericalPolicy, DomainError, canonical, digest, strict_loads
from .properties import evaluate_state, state, saturation_curve, sweep, IDEAL_PAIRS, REAL_PAIRS
from .processes import closed_process, component
from .cycles import otto, brayton, rankine, refrigeration
from .thermal import resistance, lumped, slab, exchanger

def freeze(x):
    if isinstance(x,dict): return MappingProxyType({k:freeze(v) for k,v in x.items()})
    if isinstance(x,list): return tuple(freeze(v) for v in x)
    return x

def thaw(x):
    if isinstance(x,Mapping): return {k:thaw(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)): return [thaw(v) for v in x]
    return x

@dataclass(frozen=True)
class Experiment:
    kind: str
    parameters: Mapping
    title: str = "Thermal experiment"
    schema_version: str = "1.0"
    display: Mapping = field(default_factory=dict)
    sources: tuple = ()
    def __post_init__(self):
        if self.schema_version!="1.0": raise DomainError("unsupported schema version")
        if self.kind not in REGISTRY: raise DomainError("unknown experiment kind","UNSUPPORTED_MODEL")
        if not isinstance(self.title,str) or not 1<=len(self.title)<=200: raise DomainError("invalid title")
        if not isinstance(self.parameters,Mapping) or not isinstance(self.display,Mapping): raise DomainError("expected objects")
        from .schema import validate
        validate("experiment",self.to_dict())
        p=thaw(self.parameters)
        try:
            inspect.signature(REGISTRY[self.kind]).bind(**p)
        except TypeError as exc:
            raise DomainError("invalid parameters: "+str(exc)) from exc
        canonical(p)
        object.__setattr__(self,"parameters",freeze(p))
        object.__setattr__(self,"display",freeze(thaw(self.display)))
        object.__setattr__(self,"sources",freeze(thaw(self.sources)))
    def to_dict(self):
        return {k:thaw(getattr(self,k)) for k in ("kind","parameters","title","schema_version","display","sources")}
    @classmethod
    def from_dict(cls,data):
        try: return cls(**data)
        except TypeError as exc: raise DomainError("invalid experiment fields") from exc

def fluid_spec(fluid=None):
    if fluid is None: return FluidSpec()
    if isinstance(fluid,FluidSpec): return fluid
    return FluidSpec(**fluid)

def state_query(pair,fluid=None):
    return evaluate_state(StateRequest(fluid_spec(fluid),tuple(pair.items())))

def sweep_query(fixed,axis,values,fluid=None,chunk_size=256,timeout_s=120.):
    return sweep(fluid_spec(fluid),fixed,axis,values,chunk_size=chunk_size,timeout_s=timeout_s)

def dome_query(T_K,fluid):
    return saturation_curve(fluid_spec(fluid),T_K)

def process_query(T,p,ratio=1.,kind="isothermal",n=1.,mass=1.,T2=None,fluid=None):
    return closed_process(fluid_spec(fluid),T,p,ratio,kind,n,mass,T2)

def component_query(pair,p_out,kind,eta=1.,T_out=None,fluid=None,Q_out=None,h_out=None,mass_flow=None,boundary_T=None,pump_model="exact"):
    f=fluid_spec(fluid)
    return component(f,state(f,**pair),p_out,kind,eta,T_out,Q_out=Q_out,h_out=h_out,mass_flow=mass_flow,boundary_T=boundary_T,pump_model=pump_model)

def otto_query(T1=300.,p1=100000.,compression_ratio=8.,T3=1400.,fluid=None,reservoirs=None):
    return otto(T1,p1,compression_ratio,T3,fluid_spec(fluid),reservoirs)

def brayton_query(T1=300.,p1=100000.,pressure_ratio=6.,T3=1200.,eta_c=1.,eta_t=1.,fluid=None,mass_flow=None,reservoirs=None):
    return brayton(T1,p1,pressure_ratio,T3,eta_c,eta_t,fluid_spec(fluid),mass_flow,reservoirs)

REGISTRY={
    "state":state_query,"sweep":sweep_query,"saturation":dome_query,"closed_process":process_query,
    "steady_component":component_query,"otto":otto_query,"brayton":brayton_query,"rankine":rankine,
    "refrigeration":refrigeration,"resistance":resistance,"lumped":lumped,"slab":slab,"exchanger":exchanger,
}

def available_capabilities():
    ready={}
    for backend,name in [("IF97","Water"),("HEOS","Water"),("HEOS","CO2"),("HEOS","Nitrogen"),("HEOS","R134a")]:
        key=backend+"::"+name
        try:
            f=FluidSpec(name,backend,reference_id="provider-default")
            point=state(f,T=320.,p=100000.)
            candidates=[]
            for pair in REAL_PAIRS:
                if "Q" in pair:
                    values={"T":270. if name=="R134a" else 300. if name=="Water" else 100. if name=="Nitrogen" else 260.,"p":100000. if name!="CO2" else 1000000.,"Q":0.}
                else: values=point
                try:
                    state(f,**{k:values[k] for k in pair});candidates.append(list(pair))
                except DomainError: pass
            ready[key]={"ready":True,"probed_pairs":candidates,"version":point["backend_version"]}
        except (DomainError,ValueError) as exc:
            ready[key]={"ready":False,"reason":str(exc)}
    versions={}
    for name in ("numpy","scipy","CoolProp","matplotlib","fastapi","uvicorn"):
        try: versions[name]=version(name)
        except PackageNotFoundError: versions[name]=None
    return dict(core_ready=True,real_fluid_ready=all(v["ready"] for v in ready.values()),
        video_ready=bool(shutil.which("ffmpeg") and shutil.which("ffprobe") and versions["matplotlib"]),
        backends=ready,ideal_pairs=IDEAL_PAIRS,experiments=list(REGISTRY),versions=versions,
        python=sys.version.split()[0],optional_capabilities={"G-L":"not_implemented"})

def run_experiment(experiment,*,policy=None,cancel=None):
    if isinstance(experiment,dict): experiment=Experiment.from_dict(experiment)
    data=experiment.to_dict()
    if policy is not None and not isinstance(policy,NumericalPolicy):raise DomainError("invalid numerical policy")
    fingerprint={"input":data,"policy":asdict(policy) if policy is not None else {"mode":"model_defaults"},"versions":{}}
    fingerprint["versions"]["aetherthermo"]=version("aetherthermo")
    for package in ("numpy","scipy","CoolProp"):
        try: fingerprint["versions"][package]=version(package)
        except PackageNotFoundError: fingerprint["versions"][package]=None
    t=time.perf_counter()
    diagnostics=[]
    try:
        if cancel is not None and cancel(): raise DomainError("cancelled","CANCELLED")
        pt=ACTIVE_POLICY.set(policy);ct=ACTIVE_CANCEL.set(cancel)
        try:values=REGISTRY[experiment.kind](**thaw(experiment.parameters))
        finally:ACTIVE_CANCEL.reset(ct);ACTIVE_POLICY.reset(pt)
        canonical(values)
        status=values.get("status","VALID")
        if "liquid" in values and any(values[k]["status"]!="VALID" for k in ("liquid","vapor")):status="PARTIAL_DOMAIN"
        def checks(obj):
            if isinstance(obj,dict):
                if "passed" in obj and obj["passed"] is False:return False
                if obj.get("entropy_status")=="SECOND_LAW_VIOLATION":return False
                return all(checks(v) for v in obj.values())
            if isinstance(obj,list):return all(checks(v) for v in obj)
            return True
        if not checks(values):status="NOT_QUALIFIED"
        if values.get("warnings") and status=="VALID":status="VALID_WITH_WARNINGS"
        if cancel is not None and cancel():raise DomainError("cancelled","CANCELLED")
    except DomainError as exc:
        status=exc.code;values=None;diagnostics.append({"code":status,"message":str(exc)})
    except (ValueError,TypeError,KeyError,OverflowError,ZeroDivisionError) as exc:
        status="INVALID_INPUT";values=None;diagnostics.append({"code":status,"message":str(exc)[:300]})
    return dict(schema_version="1.0",run_id=uuid.uuid4().hex,input_sha256=digest(data),
        fingerprint=digest(fingerprint),model_id=experiment.kind,status=status,
        qualified=status in ("VALID","VALID_WITH_WARNINGS"),input=data,backend_versions=fingerprint["versions"],
        numerics=fingerprint["policy"],scientific_assumptions=[{"model":experiment.kind,"basis":"canonical SI","note":"Bounded educational model; no equipment design certification"}],evidence_refs=list(data.get("sources",[])),environment={"python":sys.version.split()[0],"platform":platform.platform(),"machine":platform.machine()},values=values,diagnostics=diagnostics,elapsed_s=time.perf_counter()-t)

def compare_runs(a,b,*,comparison_policy="strict"):
    if comparison_policy not in ("strict","model_difference"):raise DomainError("unknown comparison policy")
    if a["model_id"]!=b["model_id"]:raise DomainError("different experiment models")
    pa=a["input"]["parameters"];pb=b["input"]["parameters"]
    fa=pa.get("fluid");fb=pb.get("fluid")
    if a["model_id"]=="sweep" and pa.get("axis")!=pb.get("axis"):raise DomainError("different sweep axes cannot be overlaid")
    if fa!=fb and comparison_policy!="model_difference":
        raise DomainError("different fluid identities")
    changed={k:{"a":pa.get(k),"b":pb.get(k)} for k in sorted(set(pa)|set(pb)) if pa.get(k)!=pb.get(k)}
    metrics={}
    for k,v in (a.get("values") or {}).items():
        w=(b.get("values") or {}).get(k)
        if type(v) in (float,int) and type(w) in (float,int):
            incompatible=fa!=fb and k in ("h","u","s")
            metrics[k]={"a":v,"b":w,"difference":None if incompatible else w-v,**({"reason":"incompatible reference conventions"} if incompatible else {})}
    return dict(changed_inputs=changed,metrics=metrics,statuses=[a["status"],b["status"]],comparison_policy=comparison_policy,warnings=["Reference conventions may differ; absolute energy and entropy differences are not directly comparable"] if comparison_policy=="model_difference" and pa.get("fluid")!=pb.get("fluid") else [])
