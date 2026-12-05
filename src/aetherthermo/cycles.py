"""Four bounded engineering cycle topologies."""
from .contracts import FluidSpec, DomainError, number, residual, NumericalPolicy, compatible
import math
from .properties import state
from .processes import component

def report(kind, states, legs, refrigerator=False, *, mass_flow=None, reservoirs=None):
    if len(states)<2 or len(states)!=len(legs): raise DomainError("cycle topology mismatch","NOT_QUALIFIED")
    checks=[]
    for i,l in enumerate(legs):
        a,b=states[i],states[(i+1)%len(states)]
        compatible(a,b)
        for point in (a,b,*l.get("path",[])):
            compatible(a,point)
            if point.get("phase") in (None,"unknown","critical_point","not_imposed") or any(not c.get("passed",False) for c in point.get("residuals",[])):raise DomainError("invalid intermediate cycle state","NOT_QUALIFIED")
        # The same physical state may have a different independent-pair provenance.
        for actual,expected in ((l["inlet"],a),(l["outlet"],b)):
            compatible(actual,expected)
            if actual["phase"]!=expected["phase"] or any(not math.isclose(actual[k],expected[k],rel_tol=1e-10,abs_tol=1e-6) for k in ("T","p","v","h","u","s")):
                raise DomainError("disconnected cycle leg","NOT_QUALIFIED")
        l["id"]=f"L{i+1}"
        l["from_state"]=f"S{i+1}"
        l["to_state"]=f"S{(i+1)%len(states)+1}"
        key="u" if kind=="otto" else "h"
        checks.append(residual(f"leg {i+1} first law",[l["heat"],-l["work"],a[key],-b[key]],"J/kg",NumericalPolicy(1e-6)))
    if not all(x["passed"] for x in checks): raise DomainError("cycle leg first law failed","NOT_QUALIFIED")
    qi=sum(max(0,l["heat"]) for l in legs)
    qo=sum(max(0,-l["heat"]) for l in legs)
    w=sum(l["work"] for l in legs)
    check=residual("cycle closure",[qi,-qo,-w],"J/kg",NumericalPolicy(1e-6))
    if qi<=0 or qo<=0 or not check["passed"] or (w>=0 if refrigerator else w<0):
        raise DomainError("cycle violates energy or direction constraints","NOT_QUALIFIED")
    metric=qi/(-w) if refrigerator else None if w==0 else w/qi
    if not refrigerator and metric is not None and not 0<metric<1: raise DomainError("invalid engine efficiency","NOT_QUALIFIED")
    rates=None
    if mass_flow is not None:
        if kind=="otto":raise DomainError("closed Otto cycle does not have a steady mass-flow rate")
        m=number(mass_flow,"mass flow kg/s",positive=True)
        rates={"mass_flow_kg_s":m,"heat_in_W":m*qi,"heat_out_W":m*qo,"net_work_W":m*w}
    bound=None
    if reservoirs is not None:
        if not isinstance(reservoirs,dict) or set(reservoirs)!={"hot_K","cold_K"}:raise DomainError("two explicit reservoir temperatures required")
        hot=number(reservoirs["hot_K"],"hot reservoir K",positive=True)
        cold=number(reservoirs["cold_K"],"cold reservoir K",positive=True)
        if hot<=cold:raise DomainError("reservoir temperatures not ordered")
        limit=cold/(hot-cold) if refrigerator else 1-cold/hot
        sg=qo/hot-qi/cold if refrigerator else qo/cold-qi/hot
        tol=NumericalPolicy(1e-6).atol+1e-6*(abs(qo/(hot if refrigerator else cold))+abs(qi/(cold if refrigerator else hot)))
        if sg < -tol or (metric is not None and metric>limit+1e-6*max(1.,limit)):raise DomainError("explicit two-reservoir second-law bound violated","NOT_QUALIFIED")
        bound={"hot_K":hot,"cold_K":cold,"limit":limit,"entropy_generation_J_kg_K":sg,"scope":"aggregate two-reservoir consistency; not local heat-transfer feasibility"}
    return dict(kind=kind,states=states,legs=legs,heat_in=qi,heat_out=qo,net_work=w,
                efficiency=None if refrigerator else metric,COP=metric if refrigerator else None,residuals=[check,*checks],basis="J/kg",state_ids=[f"S{i+1}" for i in range(len(states))],rates=rates,reservoir_check=bound,status="NOT_QUALIFIED" if metric is None else "VALID",warnings=["Zero net work; engine efficiency undefined"] if metric is None else [])

def leg(a,b,q,w,kind,path_type="schematic"):
    return dict(inlet=a,outlet=b,heat=q,work=w,kind=kind,path_type=path_type)

def ideal_path(fluid,l,mode,n=41):
    """Sample an admitted equilibrium path; do not interpolate irreversible legs."""
    a,b=l["inlet"],l["outlet"]
    points=[a]
    for i in range(1,n-1):
        f=i/(n-1)
        if mode=="isochoric":
            point=state(fluid,T=a["T"]+(b["T"]-a["T"])*f,v=a["v"])
        elif mode=="isobaric":
            point=state(fluid,T=a["T"]+(b["T"]-a["T"])*f,p=a["p"])
        elif mode=="isentropic":
            v=math.exp(math.log(a["v"])+(math.log(b["v"])-math.log(a["v"]))*f)
            point=state(fluid,T=a["T"]*(a["v"]/v)**(a["gamma"]-1),v=v)
        else: raise DomainError("unknown equilibrium path")
        points.append(point)
    points.append(b)
    l["path_type"]="equilibrium"
    l["path"]=points
    return l

def otto(T1=300.,p1=100000.,compression_ratio=8.,T3=1400.,fluid=FluidSpec(),reservoirs=None):
    r=number(compression_ratio,"ratio",positive=True)
    if r<=1 or fluid.backend!="ideal": raise DomainError("Otto requires ideal gas and ratio>1")
    a=state(fluid,T=T1,p=p1); gamma=a["gamma"]
    b=state(fluid,T=T1*r**(gamma-1),v=a["v"]/r)
    c=state(fluid,T=T3,v=b["v"])
    d=state(fluid,T=T3/r**(gamma-1),v=a["v"])
    if c["T"]<=b["T"] or d["T"]<=a["T"]: raise DomainError("invalid heat ordering")
    legs=[leg(a,b,0.,a["u"]-b["u"],"adiabatic"),leg(b,c,c["u"]-b["u"],0.,"isochoric"),leg(c,d,0.,c["u"]-d["u"],"adiabatic"),leg(d,a,a["u"]-d["u"],0.,"isochoric")]
    for l,mode in zip(legs,("isentropic","isochoric","isentropic","isochoric")):ideal_path(fluid,l,mode)
    return report("otto",[a,b,c,d],legs,reservoirs=reservoirs)

def brayton(T1=300.,p1=100000.,pressure_ratio=6.,T3=1200.,eta_c=1.,eta_t=1.,fluid=FluidSpec(),mass_flow=None,reservoirs=None):
    r=number(pressure_ratio,"ratio",positive=True)
    if r<=1 or fluid.backend!="ideal": raise DomainError("Brayton requires ideal gas and ratio>1")
    a=state(fluid,T=T1,p=p1); l1=component(fluid,a,p1*r,"compressor",eta_c); b=l1["outlet"]
    l2=component(fluid,b,p1*r,"heater",T_out=T3); c=l2["outlet"]
    l3=component(fluid,c,p1,"turbine",eta_t); d=l3["outlet"]
    l4=component(fluid,d,p1,"cooler",T_out=T1)
    if eta_c==1:ideal_path(fluid,l1,"isentropic")
    if eta_t==1:ideal_path(fluid,l3,"isentropic")
    ideal_path(fluid,l2,"isobaric");ideal_path(fluid,l4,"isobaric")
    return report("brayton",[a,b,c,d],[l1,l2,l3,l4],mass_flow=mass_flow,reservoirs=reservoirs)

def rankine(p_low=10000.,p_high=3000000.,T_high=700.,eta_p=.85,eta_t=.85,mass_flow=None,reservoirs=None):
    f=FluidSpec("Water","IF97",reference_id="provider-default")
    if not 0<p_low<p_high<22.064e6: raise DomainError("subcritical pressure ordering required")
    a=state(f,p=p_low,Q=0.); l1=component(f,a,p_high,"pump",eta_p); b=l1["outlet"]
    l2=component(f,b,p_high,"heater",T_out=T_high); c=l2["outlet"]
    if c["phase"] not in ("gas","supercritical_gas") and c["Q"]!=1: raise DomainError("turbine inlet not vapor")
    l3=component(f,c,p_low,"turbine",eta_t); d=l3["outlet"]
    l4=leg(d,a,a["h"]-d["h"],0.,"condenser")
    return report("rankine",[a,b,c,d],[l1,l2,l3,l4],mass_flow=mass_flow,reservoirs=reservoirs)

def refrigeration(T_evap=263.15,T_cond=313.15,eta_c=.8,mass_flow=None,reservoirs=None):
    f=FluidSpec("R134a","HEOS",reference_id="provider-default")
    if not T_evap<T_cond: raise DomainError("evaporation must be colder than condensation")
    a=state(f,T=T_evap,Q=1.); c=state(f,T=T_cond,Q=0.)
    l1=component(f,a,c["p"],"compressor",eta_c); b=l1["outlet"]
    l2=leg(b,c,c["h"]-b["h"],0.,"condenser")
    l3=component(f,c,a["p"],"throttle"); d=l3["outlet"]
    l4=leg(d,a,a["h"]-d["h"],0.,"evaporator")
    if l2["heat"]>=0 or l4["heat"]<=0: raise DomainError("incorrect refrigerator duties")
    return report("refrigeration",[a,b,c,d],[l1,l2,l3,l4],True,mass_flow=mass_flow,reservoirs=reservoirs)
