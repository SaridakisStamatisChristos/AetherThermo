import math
import numpy as np
import pytest
from scipy.integrate import quad, solve_ivp
from scipy.linalg import expm
from aetherthermo.contracts import FluidSpec, DomainError
from aetherthermo.properties import state,sweep
from aetherthermo.processes import closed_balance,steady_balance,closed_process,component
from aetherthermo.cycles import otto,brayton,rankine,refrigeration
from aetherthermo.thermal import resistance,lumped,slab,exchanger
from aetherthermo.units import convert
from aetherthermo.examples import TEMPLATES,template
from aetherthermo.sdk import run_experiment

F=FluidSpec()
W=FluidSpec("Water","IF97",reference_id="provider-default")
def test_ideal_reference_and_inverse():
    a=state(F,T=300.,p=100000.)
    assert a["rho"]==pytest.approx(1000/861,rel=1e-12)
    assert a["u"]==0 and a["h"]==86100 and a["s"]==0
    b=state(F,T=600.,p=300000.)
    assert b["h"]-b["u"]==pytest.approx(287*600)
    assert b["cp"]-b["cv"]==287
    assert b["s"]==pytest.approx(717.5*math.log(2)+287*math.log(b["v"]/a["v"]))
    for k in ("h","s","v"):
        c=state(F,p=b["p"],**{k:b[k]})
        assert c["T"]==pytest.approx(600,rel=1e-10)
    assert convert(32,"degF","K")==pytest.approx(273.15)
    assert convert(18,"delta_F","delta_K")==10
    assert convert(2,"bar","Pa")==200000

@pytest.mark.parametrize("n",[0,1-1e-10,1,1+1e-10,1.2,1.4])
def test_polytrope_independent_quadrature(n):
    v0=287*300/100000
    a=closed_process(F,300.,100000.,2.,kind="polytropic",n=n)
    expected=quad(lambda v:100000*(v0/v)**n,v0,2*v0,epsabs=1e-9)[0]
    assert a["work"]==pytest.approx(expected,rel=1e-10)
    b=a["states"][1]
    rev=closed_process(F,b["T"],b["p"],.5,kind="polytropic",n=n)
    assert rev["work"]==pytest.approx(-expected,rel=1e-10)
    assert rev["states"][1]["T"]==pytest.approx(300.,rel=1e-10)
    assert rev["heat"]==pytest.approx(-a["heat"],abs=1e-7)

def test_process_special_cases():
    a=closed_process(F,300.,100000.,1.,kind="isochoric",T2=500.)
    assert a["heat"]==pytest.approx(143500.) and a["work"]==0
    b=closed_process(F,300.,100000.,5/3,kind="isobaric")
    assert b["heat"]==pytest.approx(200900.) and b["work"]==pytest.approx(57400.)
    c=closed_process(F,300.,100000.,.5,kind="adiabatic")
    assert c["delta_s"]==pytest.approx(0,abs=1e-8) and c["heat"]==0 and c["work"]<0

def test_balance_independent_leak_and_entropy():
    assert closed_balance(700,1000,300)["energy"]["passed"]
    assert not closed_balance(710,1000,300)["energy"]["passed"]
    assert closed_balance(700,1000,300)["entropy_generation"] is None
    assert closed_balance(0,6000,6000,20,600)["entropy_generation"]==10
    assert closed_balance(0,6000,6000,1,300)["entropy_status"]=="SECOND_LAW_VIOLATION"
    a=state(F,T=300.,p=100000.);b=state(F,T=400.,p=100000.)
    assert steady_balance([(2,a)],[(2,b)],heat=2*1004.5*100)["energy"]["passed"]
    assert not steady_balance([(2,a)],[(1.9,b)],heat=2*1004.5*100)["mass"]["passed"]

def test_components_and_ideal_cycles():
    a=state(F,T=300.,p=100000.)
    c=component(F,a,400000.,"compressor",.8)
    expected=300+(300*4**(2/7)-300)/.8
    assert c["outlet"]["T"]==pytest.approx(expected,rel=1e-10)
    assert c["work"]<0
    a=state(F,T=1000.,p=400000.)
    c=component(F,a,100000.,"turbine",.85)
    assert c["outlet"]["T"]==pytest.approx(1000-.85*(1000-1000/4**(2/7)),rel=1e-10)
    assert c["work"]>0
    assert component(F,a,100000.,"throttle")["outlet"]["T"]==pytest.approx(1000)
    assert otto()["efficiency"]==pytest.approx(1-8**(-.4),rel=1e-10)
    assert brayton()["efficiency"]==pytest.approx(1-6**(-2/7),rel=1e-10)

# IAPWS R7-97(2012) Tables 5, 15, 42: v m³/kg, h kJ/kg, s kJ/(kg K).
# https://iapws.org/technical-guidance/release/IF97-Rev
@pytest.mark.parametrize("T,p,v,h,s",[
 (300.,3e6,.00100215168,115.331273,.392294792),
 (300.,80e6,.000971180894,184.142828,.368563852),
 (500.,3e6,.001202418,975.542239,2.58041912),
 (700.,.0035e6,92.3015898,3335.68375,10.1749996),
 (300.,.0035e6,39.4913866,2549.91145,8.52238967),
 (700.,30e6,.00542946619,2631.49474,5.17540298),
 (1500.,.5e6,1.38455090,5219.76855,9.65408875),
 (1500.,30e6,.0230761299,5167.23514,7.72970133),
 (2000.,30e6,.0311385219,6571.22604,8.53640523),
])
def test_iapws_tables(T,p,v,h,s):
    a=state(W,T=T,p=p)
    assert a["v"]==pytest.approx(v,rel=3e-6)
    assert a["h"]==pytest.approx(h*1000,rel=3e-6)
    assert a["s"]==pytest.approx(s*1000,rel=3e-6)

@pytest.mark.parametrize("fluid",["Water","CO2","Nitrogen","R134a"])
def test_heos_roundtrip(fluid):
    f=FluidSpec(fluid,"HEOS",reference_id="provider-default")
    for t in (320.,330.,340.,350.,360.):
        for p in (1e5,2e5,3e5,4e5):
            a=state(f,T=t,p=p)
            assert a["Q"] is None
            for key in ("h","s"):
                b=state(f,p=p,**{key:a[key]})
                assert b["T"]==pytest.approx(t,rel=1e-6,abs=1e-4)

def test_saturation_and_real_cycles():
    a=state(W,p=100000.,Q=0.);b=state(W,p=100000.,Q=1.)
    assert a["v"]<b["v"] and a["h"]<b["h"]
    for q in (.25,.5,.75):
        c=state(W,p=100000.,Q=q)
        for k in ("v","h","s"):
            assert c[k]==pytest.approx((1-q)*a[k]+q*b[k],rel=1e-6)
        assert c["cp"] is None
    r=rankine()
    assert 0<r["efficiency"]<1 and r["net_work"]>0
    c=refrigeration()
    assert c["COP"]>1 and c["net_work"]<0
    assert c["states"][3]["h"]==pytest.approx(c["states"][2]["h"],rel=1e-6)

def test_resistance():
    layers=[{"L":.1,"k":1.},{"L":.2,"k":.5}]
    a=resistance(400,300,layers)
    assert a["heat_rate"]==pytest.approx(200) and a["temperatures"][1]==pytest.approx(380)
    assert resistance(300,400,layers)["heat_rate"]==pytest.approx(-200)
    assert resistance(400,300,[{"ri":.01,"ro":.02,"k":1.}],geometry="cylinder")["heat_rate"]==pytest.approx(200*math.pi/math.log(2))

def test_lumped_against_ode():
    times=np.linspace(0,200,101).tolist()
    a=lumped(1,1000,10,1,400,300,times)
    ref=solve_ivp(lambda t,y:-.01*(y-300),[0,200],[400.],t_eval=times,rtol=1e-11,atol=1e-10)
    assert np.allclose(a["T"],ref.y[0],rtol=1e-7,atol=1e-6)
    assert all(r["passed"] for r in a["residuals"])
    assert lumped(1,1000,0,1,400,300,[0,100],Qgen=20)["T"][-1]==402

def test_slab_spatial_and_temporal_convergence():
    errors=[]
    for n in (20,40,80):
        edges=np.linspace(0,1,n+1)
        avg=n*(np.cos(np.pi*edges[:-1])-np.cos(np.pi*edges[1:]))/np.pi
        args=dict(L=1,A=1,N=n,k=1,rho=1,cp=1,initial=(300+100*avg).tolist(),left={"kind":"dirichlet","T":300},right={"kind":"dirichlet","T":300},times=[.05])
        a=slab(**args,dt=.1/n**2,method="forward")
        ref=300+100*avg*np.exp(-np.pi**2*.05)
        errors.append(np.linalg.norm(np.array(a["T"][-1])-ref)/np.sqrt(n))
        assert a["residuals"][-1]["passed"]
    assert all(math.log(a/b,2)>=1.7 for a,b in zip(errors,errors[1:]))
    n=20
    initial=300+np.sin(np.pi*(np.arange(n)+.5)/n)*100
    # Independently assemble the semidiscrete Dirichlet operator.
    K=np.diag(np.full(n,2.))+np.diag(np.full(n-1,-1.),1)+np.diag(np.full(n-1,-1.),-1)
    K[0,0]=K[-1,-1]=3
    target=.05
    exact=300+expm(-K*n*n*target)@(initial-300)
    err=[]
    for dt in (.005,.0025,.00125):
        a=slab(1,1,n,1,1,1,initial.tolist(),{"kind":"dirichlet","T":300},{"kind":"dirichlet","T":300},dt,[target])
        err.append(np.linalg.norm(np.array(a["T"][-1])-exact))
    assert all(math.log(a/b,2)>=.8 for a,b in zip(err,err[1:]))

def test_slab_insulated_and_boundary_sign():
    a=slab(1,1,5,1,1,1,[300,310,320,330,340],{"kind":"adiabatic"},{"kind":"adiabatic"},.001,[0,.02])
    assert sum(a["T"][-1])==pytest.approx(1600,rel=1e-10)
    b=slab(1,1,5,1,1,1,300,{"kind":"neumann","flux":-10},{"kind":"robin","h":0,"T":300},.001,[.02])
    assert np.mean(b["T"][-1])==pytest.approx(300.2,rel=1e-10)
    assert b["boundary_inward_W"][-1]==[10,0]
    assert b["residuals"][-1]["passed"]

def test_exchanger_reference():
    a=exchanger(100,100,100,400,300)
    assert a["effectiveness"]==.5 and a["heat_rate"]==5000 and a["LMTD"]==50
    assert exchanger(100,100,0,400,300)["heat_rate"]==0
    a=exchanger(200,100,100,400,300)
    b=exchanger(200,100,100,400,300,"parallel")
    assert a["effectiveness"]>=b["effectiveness"]
    assert a["heat_rate"]==pytest.approx(100*a["LMTD"],rel=1e-10)
    c=exchanger(100,100,1000,400,300)
    assert c["T_cold_out"]>c["T_hot_out"] and min(c["terminal_differences"])>0

@pytest.mark.parametrize("name",list(TEMPLATES))
def test_editable_gallery(name):
    result=run_experiment(template(name))
    assert result["qualified"],(name,result["status"],result["diagnostics"])

def test_if97_backward_consistent_forward_regression():
    # The first scoped run exposed a pump outlet enthalpy/volume inconsistency.
    target=195345.55883081965
    a=state(W,p=3e6,h=target)
    b=state(W,p=3e6,T=a["T"])
    assert a["h"]==pytest.approx(target,rel=1e-9)
    assert a["h"]-a["u"]==pytest.approx(a["p"]*a["v"],abs=1e-6,rel=1e-8)
    for k in ("h","u","s","v"):
        assert a[k]==pytest.approx(b[k],rel=1e-10)
    c=state(W,p=3e6,s=a["s"])
    assert c["T"]==pytest.approx(a["T"],rel=1e-9)
    f=state(W,p=1e5,Q=0.);g=state(W,p=1e5,Q=1.)
    mid=state(W,p=1e5,h=(f["h"]+g["h"])/2)
    assert mid["Q"]==pytest.approx(.5,abs=1e-9)


def test_adiabatic_entropy_balance():
    assert closed_balance(0,0,0,2)["entropy_generation"]==2
    assert closed_balance(0,0,0,-2)["entropy_status"]=="SECOND_LAW_VIOLATION"

# IAPWS R7-97(2012), p.32 Table 33. These inputs are converted
# from the published rho,T coordinates to the provider's p,T pair.
# The supplementary backward volume correlation is not the fundamental
# equation's exact inversion; the separate 1e-4 reference envelope
# accounts for its published approximation away from the critical locus.
@pytest.mark.parametrize("T,p,rho,h,s",[
 (650.,25.5837018e6,500.,1863.43019,4.05427273),
 (650.,22.2930643e6,200.,2375.12401,4.85438792),
 (750.,78.3095639e6,500.,2258.68845,4.46971906)])
def test_iapws_region3_table33(T,p,rho,h,s):
    a=state(W,T=T,p=p)
    assert a["rho"]==pytest.approx(rho,rel=1e-4)
    assert a["h"]==pytest.approx(h*1000,rel=1e-4)
    assert a["s"]==pytest.approx(s*1000,rel=1e-4)

@pytest.mark.parametrize("backend",["IF97","HEOS"])
def test_saturation_clapeyron_and_ambiguity(backend):
    f=FluidSpec("Water",backend,reference_id="provider-default")
    T=400.
    a=state(f,T=T,Q=0.);b=state(f,T=T,Q=1.)
    slope=(state(f,T=T+.01,Q=0.)["p"]-state(f,T=T-.01,Q=0.)["p"])/.02
    assert slope==pytest.approx((b["h"]-a["h"])/(T*(b["v"]-a["v"])),rel=1e-3)
    mid=state(f,T=T,Q=.5)
    assert mid["vapor_volume_fraction"]==pytest.approx(b["v"]/(a["v"]+b["v"]),rel=1e-6)
    with pytest.raises(DomainError) as err:state(f,T=T,p=a["p"])
    assert err.value.code=="AMBIGUOUS_PHASE"
    for q in (-.01,1.01):
        with pytest.raises(DomainError):state(f,T=T,Q=q)
    with pytest.raises(DomainError):state(f,T=647.096,Q=.5)
