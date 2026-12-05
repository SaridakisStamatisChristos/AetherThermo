"""Four bounded engineering cycle topologies."""
from .contracts import FluidSpec, DomainError, number, residual, NumericalPolicy
from .properties import state
from .processes import component

def report(kind, states, legs, refrigerator=False):
    qi=sum(max(0,l["heat"]) for l in legs)
    qo=sum(max(0,-l["heat"]) for l in legs)
    w=sum(l["work"] for l in legs)
    check=residual("cycle closure",[qi,-qo,-w],"J/kg",NumericalPolicy(1e-6))
    if qi<=0 or qo<=0 or not check["passed"] or (w>=0 if refrigerator else w<=0):
        raise DomainError("cycle violates energy or direction constraints","NOT_QUALIFIED")
    metric=qi/(-w) if refrigerator else w/qi
    if not refrigerator and not 0<metric<1: raise DomainError("invalid engine efficiency","NOT_QUALIFIED")
    return dict(kind=kind,states=states,legs=legs,heat_in=qi,heat_out=qo,net_work=w,
                efficiency=None if refrigerator else metric,COP=metric if refrigerator else None,residuals=[check],basis="J/kg")

def leg(a,b,q,w,kind,path_type="schematic"):
    return dict(inlet=a,outlet=b,heat=q,work=w,kind=kind,path_type=path_type)

def otto(T1=300.,p1=100000.,compression_ratio=8.,T3=1400.,fluid=FluidSpec()):
    r=number(compression_ratio,"ratio",positive=True)
    if r<=1 or fluid.backend!="ideal": raise DomainError("Otto requires ideal gas and ratio>1")
    a=state(fluid,T=T1,p=p1); gamma=a["gamma"]
    b=state(fluid,T=T1*r**(gamma-1),v=a["v"]/r)
    c=state(fluid,T=T3,v=b["v"])
    d=state(fluid,T=T3/r**(gamma-1),v=a["v"])
    if c["T"]<=b["T"] or d["T"]<=a["T"]: raise DomainError("invalid heat ordering")
    return report("otto",[a,b,c,d],[leg(a,b,0.,a["u"]-b["u"],"adiabatic"),
        leg(b,c,c["u"]-b["u"],0.,"isochoric"),leg(c,d,0.,c["u"]-d["u"],"adiabatic"),leg(d,a,a["u"]-d["u"],0.,"isochoric")])

def brayton(T1=300.,p1=100000.,pressure_ratio=6.,T3=1200.,eta_c=1.,eta_t=1.,fluid=FluidSpec()):
    r=number(pressure_ratio,"ratio",positive=True)
    if r<=1 or fluid.backend!="ideal": raise DomainError("Brayton requires ideal gas and ratio>1")
    a=state(fluid,T=T1,p=p1); l1=component(fluid,a,p1*r,"compressor",eta_c); b=l1["outlet"]
    l2=component(fluid,b,p1*r,"heater",T_out=T3); c=l2["outlet"]
    l3=component(fluid,c,p1,"turbine",eta_t); d=l3["outlet"]
    l4=component(fluid,d,p1,"cooler",T_out=T1)
    return report("brayton",[a,b,c,d],[l1,l2,l3,l4])

def rankine(p_low=10000.,p_high=3000000.,T_high=700.,eta_p=.85,eta_t=.85):
    f=FluidSpec("Water","IF97",reference_id="provider-default")
    if not 0<p_low<p_high<22.064e6: raise DomainError("subcritical pressure ordering required")
    a=state(f,p=p_low,Q=0.); l1=component(f,a,p_high,"pump",eta_p); b=l1["outlet"]
    l2=component(f,b,p_high,"heater",T_out=T_high); c=l2["outlet"]
    if c["phase"] not in ("gas","supercritical_gas") and c["Q"]!=1: raise DomainError("turbine inlet not vapor")
    l3=component(f,c,p_low,"turbine",eta_t); d=l3["outlet"]
    l4=leg(d,a,a["h"]-d["h"],0.,"condenser")
    return report("rankine",[a,b,c,d],[l1,l2,l3,l4])

def refrigeration(T_evap=263.15,T_cond=313.15,eta_c=.8):
    f=FluidSpec("R134a","HEOS",reference_id="provider-default")
    if not T_evap<T_cond: raise DomainError("evaporation must be colder than condensation")
    a=state(f,T=T_evap,Q=1.); c=state(f,T=T_cond,Q=0.)
    l1=component(f,a,c["p"],"compressor",eta_c); b=l1["outlet"]
    l2=leg(b,c,c["h"]-b["h"],0.,"condenser")
    l3=component(f,c,a["p"],"throttle"); d=l3["outlet"]
    l4=leg(d,a,a["h"]-d["h"],0.,"evaporator")
    if l2["heat"]>=0 or l4["heat"]<=0: raise DomainError("incorrect refrigerator duties")
    return report("refrigeration",[a,b,c,d],[l1,l2,l3,l4],True)
