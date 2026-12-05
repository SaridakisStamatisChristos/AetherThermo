"""Signed balances: heat into system, work out of system."""
import math
from .contracts import DomainError, number, compatible, residual, NumericalPolicy
from .properties import state
from .units import in_units

def closed_balance(delta_u, heat, work, delta_s=None, boundary_T=None,*,delta_ke=0.,delta_pe=0.):
    heat,work,delta_u,delta_ke,delta_pe=(in_units(v,"J") for v in (heat,work,delta_u,delta_ke,delta_pe))
    energy=residual("Q-W-dU-dKE-dPE",[heat,-work,-delta_u,-delta_ke,-delta_pe],"J")
    sg=None
    if delta_s is not None:
        delta_s=in_units(delta_s,"J/K")
        if boundary_T is not None:sg=delta_s-heat/number(in_units(boundary_T,"K"),"boundary T",positive=True)
        elif heat==0:sg=delta_s
    return dict(energy=energy,terms={"heat_J":heat,"work_J":work,"delta_u_J":delta_u,"delta_ke_J":delta_ke,"delta_pe_J":delta_pe},entropy_generation=sg,entropy_status="UNKNOWN_BOUNDARY" if sg is None else ("VALID" if sg>=-1e-8 else "SECOND_LAW_VIOLATION"))

def steady_balance(inlets,outlets,heat=0.,work=0.,boundary_T=None,*,inlet_motion=None,outlet_motion=None):
    if not inlets or not outlets: raise DomainError("inlets and outlets required")
    heat,work=in_units(heat,"W"),in_units(work,"W")
    inlets=[(in_units(m,"kg/s"),s) for m,s in inlets];outlets=[(in_units(m,"kg/s"),s) for m,s in outlets]
    base=inlets[0][1]
    for m,s in inlets+outlets:
        number(m,"mass flow",positive=True);compatible(base,s)
    mi=[m for m,s in inlets]; mo=[m for m,s in outlets]
    mass=residual("mass",mi+[-m for m in mo],"kg/s")
    def terms(streams,motion):
        if motion is None:motion=[(0.,0.)]*len(streams)
        if len(motion)!=len(streams):raise DomainError("motion count differs from streams")
        return [m*(s["h"]+number(v,"speed m/s",nonnegative=True)**2/2+9.80665*number(z,"elevation m")) for (m,s),(v,z) in zip(streams,motion)]
    incoming,outgoing=terms(inlets,inlet_motion),terms(outlets,outlet_motion)
    energy=residual("steady energy",[heat,-work]+incoming+[-v for v in outgoing],"W",NumericalPolicy(1e-6))
    sg=math.fsum([m*s["s"] for m,s in outlets]+[-m*s["s"] for m,s in inlets])
    if heat!=0: sg=None if boundary_T is None else sg-heat/number(boundary_T,"boundary T",positive=True)
    return dict(mass=mass,energy=energy,terms={"heat_W":heat,"work_W":work,"inlet_energy_W":incoming,"outlet_energy_W":outgoing},entropy_generation=sg,entropy_status="UNKNOWN_BOUNDARY" if sg is None else ("VALID" if sg>=-1e-7 else "SECOND_LAW_VIOLATION"))

def closed_process(fluid,T,p,ratio=1.,kind="isothermal",n=1.,mass=1.,T2=None):
    if fluid.backend!="ideal": raise DomainError("closed path requires ideal model")
    a=state(fluid,T=T,p=p)
    m=number(mass,"mass",positive=True)
    if kind=="isochoric":
        if ratio!=1: raise DomainError("isochoric volume ratio must be 1")
        b=state(fluid,T=number(T2,"T2",positive=True),v=a["v"])
        w=0.
        path=[state(fluid,T=T+(T2-T)*i/64,v=a["v"]) for i in range(65)]
    else:
        ratio=number(ratio,"volume ratio",positive=True)
        exponents={"isothermal":1.,"isobaric":0.,"adiabatic":a["gamma"],"polytropic":number(n,"n")}
        if kind not in exponents: raise DomainError("unsupported path")
        n=exponents[kind]; l=math.log(ratio); z=(1-n)*l
        if abs(z)>700: raise DomainError("path overflow","OUT_OF_DOMAIN")
        b=state(fluid,T=T*math.exp(z),v=a["v"]*ratio)
        if T2 is not None and not math.isclose(number(T2,"T2",positive=True),b["T"],rel_tol=1e-10,abs_tol=1e-8):raise DomainError("inconsistent final temperature and volume ratio")
        w=m*fluid.R*T*(l if n==1 else math.expm1(z)/(1-n))
        path=[state(fluid,T=T*math.exp(z*i/64),v=a["v"]*math.exp(l*i/64)) for i in range(65)]
    du=m*(b["u"]-a["u"]); ds=m*(b["s"]-a["s"])
    q=0. if kind=="adiabatic" else du+w
    return dict(states=[a,b],path=path,heat=q,work=w,delta_u=du,delta_s=ds,mass_kg=m,specific={"heat":q/m,"work":w/m,"delta_u":du/m,"delta_s":ds/m,"energy_units":"J/kg","entropy_units":"J/(kg K)"},balance=closed_balance(du,q,w,ds),basis="J",assumption="quasi-static ideal gas")

def component(fluid, inlet, p_out, kind, eta=1.,T_out=None,*,Q_out=None,h_out=None,mass_flow=None,boundary_T=None,pump_model="exact"):
    p_out=number(p_out,"outlet p",positive=True)
    verified=state(fluid,**inlet["pair"])
    compatible(inlet,verified)
    for key in ("T","p","h","u","s","v","rho"):
        if not math.isclose(inlet[key],verified[key],rel_tol=1e-9,abs_tol=1e-7):raise DomainError("inlet differs from canonical state")
    h=inlet["h"]; p=inlet["p"]; iso=None
    if pump_model not in ("exact","incompressible") or kind!="pump" and pump_model!="exact":raise DomainError("unsupported pump model")
    if kind not in ("heater","cooler") and any(x is not None for x in (T_out,Q_out,h_out)):raise DomainError("outlet pair not admitted for this component")
    if kind in ("turbine","compressor","pump"):
        eta=number(eta,"eta",positive=True)
        if eta>1 or (kind=="turbine" and p_out>=p) or (kind!="turbine" and p_out<=p):
            raise DomainError("invalid efficiency or pressure direction")
        if kind=="pump" and inlet["phase"]!="liquid" and inlet["Q"]!=0: raise DomainError("pump requires liquid inlet")
        if kind=="compressor" and inlet["phase"] not in ("gas","supercritical_gas","ideal_gas_model") and inlet["Q"]!=1: raise DomainError("compressor requires vapor inlet")
        iso=state(fluid,p=p_out,s=inlet["s"])
        dh=iso["h"]-h
        if (kind=="turbine" and dh>=0) or (kind!="turbine" and dh<=0): raise DomainError("wrong isentropic enthalpy change")
        lift=inlet["v"]*(p_out-p) if kind=="pump" and pump_model=="incompressible" else dh
        out=state(fluid,p=p_out,h=h+(eta*lift if kind=="turbine" else lift/eta))
        q=0.; w=h-out["h"]
    elif kind=="throttle":
        if p_out>=p: raise DomainError("throttle requires pressure drop")
        out=state(fluid,p=p_out,h=h); q=w=0.
    elif kind in ("heater","cooler"):
        if p_out!=p: raise DomainError("heater/cooler requires constant pressure")
        targets=[(k,v) for k,v in (("T",T_out),("Q",Q_out),("h",h_out)) if v is not None]
        if len(targets)!=1:raise DomainError("one heater/cooler outlet property required")
        out=state(fluid,p=p,**dict(targets)); q=out["h"]-h; w=0.
        if (kind=="heater" and q<0) or (kind=="cooler" and q>0): raise DomainError("wrong heat direction")
    else: raise DomainError("unsupported component")
    if kind=="pump" and out["phase"]!="liquid" and out["Q"]!=0:raise DomainError("pump outlet must remain liquid")
    if kind=="compressor" and out["phase"] not in ("gas","supercritical_gas","supercritical","ideal_gas_model") and out["Q"]!=1:raise DomainError("compressor outlet must remain vapor")
    check=steady_balance([(1.,inlet)],[(1.,out)],q,w,boundary_T)
    if not check["energy"]["passed"] or check["entropy_status"]=="SECOND_LAW_VIOLATION":
        raise DomainError("component balance failed","NOT_QUALIFIED")
    rates=None
    if mass_flow is not None:
        m=number(mass_flow,"mass flow",positive=True)
        rates={"mass_flow_kg_s":m,"heat_W":m*q,"work_W":m*w,"balance":steady_balance([(m,inlet)],[(m,out)],m*q,m*w,boundary_T)}
    return dict(kind=kind,inlet=inlet,outlet=out,isentropic_outlet=iso,heat=q,work=w,balance=check,basis="J/kg",path_type="schematic",rates=rates,pump_model=pump_model,approximation_delta_h=(lift-dh) if kind=="pump" and pump_model=="incompressible" else None,warnings=["Incompressible educational pump approximation; exact EOS comparison retained"] if kind=="pump" and pump_model=="incompressible" else [])
