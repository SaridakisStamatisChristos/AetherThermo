"""Ideal gas and explicit CoolProp backends; mass basis, SI only."""
from dataclasses import asdict
import math
import time
from .contracts import DomainError, FluidSpec, StateRequest, number, residual, NumericalPolicy, checkpoint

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

def if97_inverse(x, PropsSI, name):
    """Refine the IF97 backward pair against forward equations.

    Backward temperature correlations are approximate. Reusing the input h/s
    with forward u/rho can break the enthalpy identity. Solve a bounded
    isobaric forward equation instead and return a single consistent pair.
    """
    from scipy.optimize import brentq
    p=x["p"]
    k="h" if "h" in x else "s"
    key=OUTPUTS[k]
    target=x[k]
    lo=273.15
    hi=2273.15 if p<=50e6 else 1073.15
    if not 0<p<=100e6:
        raise DomainError("outside IF97 pressure domain","OUT_OF_DOMAIN")
    if PropsSI("ptriple",name)<p<PropsSI("pcrit",name):
        ts=PropsSI("T","P",p,"Q",0.,name)
        a=PropsSI(key,"P",p,"Q",0.,name)
        b=PropsSI(key,"P",p,"Q",1.,name)
        if a<=target<=b and b>a:
            return {"p":p,"Q":(target-a)/(b-a)}, "saturation_lever"
        # CoolProp rejects P,T pairs within its saturation proximity band.
        # Leave the gap explicitly unresolved, rather than force a phase.
        # IF97 7.1 rejects P,T within 3.3e-3 percent in *pressure*.
        # Find a valid bracketing endpoint, moving only the bracket (never
        # the requested state). The output residual still must close.
        direction=-1 if target<a else 1
        offset=max(1e-4,ts*2e-6)
        for _ in range(16):
            edge=ts+direction*offset
            if not lo<edge<hi:raise DomainError("no valid saturation-side bracket","OUT_OF_DOMAIN")
            try:
                PropsSI(key,"P",p,"T",edge,name)
                break
            except ValueError as exc:
                if "saturation" not in str(exc).lower():raise
                offset*=2
        else:raise DomainError("no valid saturation-side bracket","AMBIGUOUS_PHASE")
        if direction<0:hi=edge
        else:lo=edge
    if lo>=hi:raise DomainError("no admissible IF97 temperature bracket","OUT_OF_DOMAIN")
    def fun(t):return PropsSI(key,"P",p,"T",t,name)-target
    fl,fh=fun(lo),fun(hi)
    if not (math.isfinite(fl) and math.isfinite(fh)) or fl>0 or fh<0:
        raise DomainError("IF97 target outside admitted single-phase bracket or too close to saturation","OUT_OF_DOMAIN")
    t=brentq(fun,lo,hi,xtol=1e-9,rtol=1e-13,maxiter=100)
    err=fun(t)
    if abs(err)>1e-6+1e-9*abs(target):
        raise DomainError("IF97 forward inversion residual failed","NUMERICAL_FAILURE")
    return {"p":p,"T":t}, "bracketed_forward"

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
    resolved=x
    inversion=None
    try:
        if fluid.backend=="IF97" and "p" in x and ("h" in x or "s" in x):
            resolved,inversion=if97_inverse(x,PropsSI,name)
        args=[item for k,v in resolved.items() for item in (INPUTS[k],v)]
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
    vals["vapor_volume_fraction"]=None
    if vals["Q"] is not None:
        q=vals["Q"]
        if q in (0.,1.):vals["vapor_volume_fraction"]=q
        else:
            vf=1/PropsSI("Dmass","P",vals["p"],"Q",0.,name)
            vg=1/PropsSI("Dmass","P",vals["p"],"Q",1.,name)
            vals["vapor_volume_fraction"]=q*vg/((1-q)*vf+q*vg)
    vals["phase"]=phase
    vals["formulation"]="IAPWS-IF97" if fluid.backend=="IF97" else "CoolProp HEOS pure-fluid EOS"
    vals["region"]=None  # backend API does not expose a reliable IF97 region number
    vals["backend_version"]=CoolProp.__version__
    vals["resolved_pair"]=resolved
    vals["inversion"]=inversion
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
        raise DomainError("enthalpy identity failed: "+str(check["value"]),"NUMERICAL_FAILURE")
    checks=[check]
    for key,target in x.items():
        if key in v and v[key] is not None:
            c=residual("input "+key,[v[key],-target],{"T":"K","p":"Pa","v":"m3/kg","rho":"kg/m3","h":"J/kg","s":"J/kg K","Q":"1"}[key], policy or NumericalPolicy(1e-6 if f.backend!="ideal" else 1e-10,1e-6))
            if not c["passed"]:raise DomainError("independent input residual failed: "+key,"NUMERICAL_FAILURE")
            checks.append(c)
    v.setdefault("vapor_volume_fraction",None)
    v.setdefault("gamma",None)
    v["dpdT_v"]=f.R/v["v"] if f.backend=="ideal" else None
    v["dpdv_T"]=-v["p"]/v["v"] if f.backend=="ideal" else None
    return {**v,"fluid":asdict(f),"pair":x,"basis":"mass","residuals":checks,"property_status":{k:"UNDEFINED_OR_UNSUPPORTED" if v[k] is None else "VALID" for k in ("Q","cp","cv","gamma","vapor_volume_fraction","dpdT_v","dpdv_T")}}

def state(fluid, **pair):
    return evaluate_state(StateRequest(fluid,tuple(pair.items())))

def sweep(fluid, fixed, axis, values, *, chunk_size=256, timeout_s=120.):
    if not 1<=len(values)<=10001 or axis in fixed or len(fixed)!=1:
        raise DomainError("invalid sweep size or axis","RESOURCE_LIMIT")
    from .contracts import integer
    integer(chunk_size,"chunk_size",1,10001)
    deadline=time.monotonic()+number(timeout_s,"timeout",positive=True)
    rows=[]
    for start in range(0,len(values),chunk_size):
      for val in values[start:start+chunk_size]:
        checkpoint()
        if time.monotonic()>=deadline:raise DomainError("sweep deadline exceeded","RESOURCE_LIMIT")
        try: rows.append(dict(coordinate=val,valid=True,state=state(fluid,**fixed,**{axis:val})))
        except DomainError as exc: rows.append(dict(coordinate=val,valid=False,status=exc.code,message=str(exc),state=None))
    if time.monotonic()>=deadline:raise DomainError("sweep deadline exceeded","RESOURCE_LIMIT")
    return dict(rows=rows,status="VALID" if all(r["valid"] for r in rows) else "PARTIAL_DOMAIN")

def saturation_curve(fluid, T_K, *, policy=None):
    if fluid.backend=="ideal": raise DomainError("ideal gas has no saturation","UNSUPPORTED_MODEL")
    from .contracts import ACTIVE_POLICY
    token=ACTIVE_POLICY.set(policy if policy is not None else ACTIVE_POLICY.get())
    try:return dict(liquid=sweep(fluid,{"Q":0},"T",T_K),vapor=sweep(fluid,{"Q":1},"T",T_K))
    finally:ACTIVE_POLICY.reset(token)
