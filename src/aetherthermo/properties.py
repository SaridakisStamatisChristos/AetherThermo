"""Ideal gas and explicit CoolProp backends; mass basis, SI only."""
from dataclasses import asdict
import math
from .contracts import DomainError, FluidSpec, StateRequest, number, residual, NumericalPolicy

IDEAL_PAIRS = (("T","p"),("T","v"),("T","rho"),("p","v"),("p","h"),("p","s"))
REAL_PAIRS = (("T","p"),("p","h"),("p","s"),("T","rho"),("p","Q"),("T","Q"))
OUTPUTS = {"T":"T","p":"P","rho":"Dmass","h":"Hmass","u":"Umass","s":"Smass","cp":"Cpmass","cv":"Cvmass"}
INPUTS = {**OUTPUTS,"Q":"Q"}

def ideal(fluid, x):
    R,cp=fluid.R,fluid.cp
    cv=cp-R
    T,p=x.get("T"),x.get("p")
    v=x.get("v")
    if "rho" in x: v=1/x["rho"]
    if T is not None and v is not None: p=R*T/v
    elif p is not None and v is not None: T=p*v/R
    elif "h" in x: T=fluid.T0+(x["h"]-fluid.h0)/cp
    elif "s" in x:
        exponent=(x["s"]-fluid.s0+R*(math.log(p)-math.log(fluid.p0)))/cp
        if not -700<exponent<700: raise DomainError("entropy inversion overflow","OUT_OF_DOMAIN")
        T=fluid.T0*math.exp(exponent)
    T=number(T,"T",positive=True); p=number(p,"p",positive=True)
    if not 200<=T<=1500 or not 1000<=p<=30_000_000:
        raise DomainError("outside illustrative ideal-gas domain","OUT_OF_DOMAIN")
    v=R*T/p
    return dict(T=T,p=p,v=v,rho=1/v,h=fluid.h0+cp*(T-fluid.T0),u=fluid.u0+cv*(T-fluid.T0),
                s=fluid.s0+cp*(math.log(T)-math.log(fluid.T0))-R*(math.log(p)-math.log(fluid.p0)),
                cp=cp,cv=cv,gamma=cp/cv,Q=None,phase="ideal_gas_model",backend_version="analytic-v1")

def real(fluid,x):
    try:
        import CoolProp
        from CoolProp.CoolProp import PropsSI, PhaseSI
    except ImportError as exc:
        raise DomainError("CoolProp unavailable","UNSUPPORTED_MODEL") from exc
    name=fluid.backend+"::"+fluid.id
    if "Q" in x:
        try:
            if ("T" in x and not PropsSI("Ttriple",name)<x["T"]<PropsSI("Tcrit",name)) or ("p" in x and not PropsSI("ptriple",name)<x["p"]<PropsSI("pcrit",name)):
                raise DomainError("quality requires subcritical coexistence","OUT_OF_DOMAIN")
        except ValueError as exc:
            if isinstance(exc,DomainError): raise
            raise DomainError("saturation limits unavailable","NUMERICAL_FAILURE") from exc
    args=[item for k,v in x.items() for item in (INPUTS[k],v)]
    try:
        vals={k:float(PropsSI(v,*args,name)) for k,v in OUTPUTS.items() if k not in ("cp","cv")}
        phase=PhaseSI(*args,name)
        if phase in ("unknown","not_imposed","critical_point"):
            raise DomainError("unsupported phase","OUT_OF_DOMAIN")
        q=float(PropsSI("Q",*args,name))
    except ValueError as exc:
        if isinstance(exc,DomainError): raise
        msg=str(exc).lower()
        code="AMBIGUOUS_PHASE" if "saturation" in msg and "within" in msg else "OUT_OF_DOMAIN"
        raise DomainError("backend rejected state: "+str(exc)[:240],code) from exc
    vals["v"]=1/number(vals["rho"],"density",positive=True)
    vals["Q"]=q if math.isfinite(q) and 0<=q<=1 else None
    vals["phase"]=phase
    vals["backend_version"]=CoolProp.__version__
    vals["cp"]=vals["cv"]=None
    if phase!="twophase" and vals["Q"] is None:
        for k in ("cp","cv"):
            try:
                vals[k]=number(float(PropsSI(OUTPUTS[k],*args,name)),k,positive=True)
            except ValueError:
                pass
    return vals

def evaluate_state(req: StateRequest, *, policy=None):
    f=req.fluid
    x=dict(req.pair)
    allowed=IDEAL_PAIRS if f.backend=="ideal" else REAL_PAIRS
    if f.backend=="IF97": allowed=tuple(p for p in allowed if p!=("T","rho"))
    if not any(set(x)==set(p) for p in allowed):
        raise DomainError("unsupported independent pair","UNSUPPORTED_MODEL")
    v=ideal(f,x) if f.backend=="ideal" else real(f,x)
    for k in ("T","p","rho","v","h","u","s"):
        number(v[k],k,positive=k in ("T","p","rho","v"))
    check=residual("h-u-pv",[v["h"],-v["u"],-v["p"]*v["v"]],"J/kg",policy or NumericalPolicy(1e-6 if f.backend!="ideal" else 1e-10,1e-6))
    if not check["passed"]:
        raise DomainError("enthalpy identity failed","NUMERICAL_FAILURE")
    return {**v,"fluid":asdict(f),"pair":x,"residuals":[check],"property_status":{k:"UNDEFINED_OR_UNSUPPORTED" if v[k] is None else "VALID" for k in ("Q","cp","cv")}}

def state(fluid, **pair):
    return evaluate_state(StateRequest(fluid,tuple(pair.items())))

def sweep(fluid, fixed, axis, values):
    if len(values)>10001 or axis in fixed or len(fixed)!=1:
        raise DomainError("invalid sweep size or axis","RESOURCE_LIMIT")
    rows=[]
    for val in values:
        try: rows.append(dict(coordinate=val,valid=True,state=state(fluid,**fixed,**{axis:val})))
        except DomainError as exc: rows.append(dict(coordinate=val,valid=False,status=exc.code,message=str(exc),state=None))
    return dict(rows=rows,status="VALID" if all(r["valid"] for r in rows) else "PARTIAL_DOMAIN")

def saturation_curve(fluid, T_K, *, policy=None):
    if fluid.backend=="ideal": raise DomainError("ideal gas has no saturation","UNSUPPORTED_MODEL")
    return dict(liquid=sweep(fluid,{"Q":0},"T",T_K),vapor=sweep(fluid,{"Q":1},"T",T_K))
