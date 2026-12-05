"""Acceptance tests tied to original A-F handoff, exercising production paths."""
import copy
import math
import pytest
import numpy as np
from aetherthermo.contracts import DomainError,FluidSpec,canonical
from aetherthermo.examples import template
from aetherthermo.properties import state,sweep
from aetherthermo.processes import closed_balance,steady_balance,closed_process,component
from aetherthermo.cycles import report,otto
from aetherthermo.thermal import resistance,lumped,slab,exchanger
from aetherthermo.units import Quantity,convert
from aetherthermo.storage import migrate_project,load_project,contained
F=FluidSpec()
def test_A2_units_and_C1_typed_balance():
    assert convert(0,"degC","K")==pytest.approx(273.15)
    assert convert(18,"delta_F","delta_K")==10
    assert convert(2,"bar","Pa")==200000
    assert convert(1,"kJ/kg","J/kg")==1000
    assert closed_balance(Quantity(700,"J"),Quantity(1000,"J"),Quantity(300,"J"))["energy"]["passed"]
    with pytest.raises(DomainError):closed_balance(Quantity(700,"W"),1000,300)
    a=state(F,T=300,p=1e5)
    with pytest.raises(DomainError):steady_balance([(1,a)],[(1,a)],heat=Quantity(1,"J"))
    assert not closed_balance(700,1000,-300)["energy"]["passed"]
    assert closed_balance(0,0,0,1)["entropy_generation"]==1

def test_A3_zero_enthalpy_and_undefined_derivatives():
    f=FluidSpec(h0=0.,u0=-86100.)
    a=state(f,T=300,p=1e5)
    assert a["h"]==0 and a["dpdT_v"]==pytest.approx(f.R/a["v"])
    b=state(FluidSpec("Water","HEOS",reference_id="provider-default"),T=320,p=1e5)
    assert b["dpdT_v"] is None and b["property_status"]["dpdT_v"]=="UNDEFINED_OR_UNSUPPORTED"

def test_A5_migration_backup_and_paths(tmp_path):
    a=template("otto");source=tmp_path/"old.json";raw=canonical(a.to_dict());source.write_bytes(raw)
    target=tmp_path/"new";record=migrate_project(source,target)
    assert source.read_bytes()==raw==(target/"original.json").read_bytes()
    assert load_project(target).to_dict()==a.to_dict()
    assert record["source_format"]=="bare-v1"
    with pytest.raises(DomainError):migrate_project(source,target)
    bad=a.to_dict();bad["schema_version"]="2.0";source.write_bytes(canonical(bad))
    with pytest.raises(DomainError):migrate_project(source,tmp_path/"bad")
    assert not (tmp_path/"bad").exists()
    for path in ("../escape","C:\\escape","..\\escape","x:stream"):
        with pytest.raises(DomainError):contained(target,path)

@pytest.mark.parametrize("name",["Water","CO2","Nitrogen","R134a"])
def test_B4_phase_limits_and_lever(name):
    from CoolProp.CoolProp import PropsSI
    f=FluidSpec(name,"HEOS",reference_id="provider-default")
    ref="HEOS::"+name;lo=PropsSI("Ttriple",ref);hi=PropsSI("Tcrit",ref);T=(lo+hi)/2
    a,b=state(f,T=T,Q=0.),state(f,T=T,Q=1.)
    assert a["h"]<b["h"] and a["v"]<b["v"]
    for q in (.25,.5,.75):
        c=state(f,T=T,Q=q)
        for k in ("h","v","s"):assert c[k]==pytest.approx((1-q)*a[k]+q*b[k],rel=1e-6,abs=1e-6)
    for t in (lo,hi):
        with pytest.raises(DomainError):state(f,T=t,Q=.5)
    out=sweep(f,{"Q":.5},"T",[T,hi,T])
    assert [r["valid"] for r in out["rows"]]==[True,False,True]

def test_B5_chunk_equivalence(monkeypatch):
    vals=[300,400,-1,500]
    assert sweep(F,{"p":1e5},"T",vals,chunk_size=1)==sweep(F,{"p":1e5},"T",vals,chunk_size=3)
    # A clock with finite platform resolution may return identical readings.
    # Inject deterministic expiry rather than depending on scheduler timing.
    ticks=iter([10.,10.,11.])
    with monkeypatch.context() as m:
        m.setattr("aetherthermo.properties.time.monotonic",lambda:next(ticks))
        with pytest.raises(DomainError,match="deadline"):sweep(F,{"p":1e5},"T",vals,timeout_s=.5)
    with pytest.raises(DomainError,match="deadline"):sweep(F,{"p":1e5},"T",vals,timeout_s=1e-20)

def test_C2_endpoint_constraint():
    with pytest.raises(DomainError):closed_process(F,300,1e5,2,"isothermal",T2=400)
    assert closed_process(F,300,1e5,2,"isothermal",T2=300)["states"][-1]["T"]==300

def test_C3_C4_device_signs():
    a=state(F,T=300,p=1e5);b=state(F,T=1000,p=4e5)
    assert -component(F,a,4e5,"compressor",eta=.8)["work"]>-component(F,a,4e5,"compressor")["work"]
    assert component(F,b,1e5,"turbine",eta=.8)["work"]<component(F,b,1e5,"turbine")["work"]
    assert component(F,a,1e5,"heater",T_out=400)["balance"]["entropy_generation"] is None
    assert component(F,a,1e5,"heater",T_out=400,boundary_T=500)["balance"]["entropy_generation"]>0
    for kind in ("heater","cooler"):
        with pytest.raises(DomainError):component(F,a,2e5,kind,T_out=400)
    w=FluidSpec("Water","IF97",reference_id="provider-default");l=state(w,p=1e5,Q=0.)
    h=component(w,l,1e5,"heater",Q_out=.5);assert h["outlet"]["Q"]==pytest.approx(.5)
    with pytest.raises(DomainError):component(w,h["outlet"],2e5,"compressor")

def test_C5_cycle_faults():
    a=otto();legs=copy.deepcopy(a["legs"]);legs[0]["heat"]+=10
    with pytest.raises(DomainError):report("otto",a["states"],legs)
    legs=copy.deepcopy(a["legs"]);legs[0]["path"][1]["phase"]="unknown"
    with pytest.raises(DomainError):report("otto",a["states"],legs)
    legs=copy.deepcopy(a["legs"]);legs[0]["outlet"]["T"]+=10
    with pytest.raises(DomainError):report("otto",a["states"],legs)
    s=a["states"][0];legs=[{"inlet":s,"outlet":s,"heat":q,"work":q,"kind":"test"} for q in (100,-100)]
    z=report("otto",[s,s],legs);assert z["efficiency"] is None and z["status"]=="NOT_QUALIFIED"

def test_D1_layer_splitting_and_insulation():
    a=resistance(400,300,[{"L":.2,"k":2}])
    b=resistance(400,300,[{"L":.1,"k":2},{"L":.1,"k":2}])
    assert a["heat_rate"]==pytest.approx(b["heat_rate"])
    assert resistance(400,300,[{"L":.2,"k":2}],h_left=0,h_right=0)["temperatures"]==[None,None]
    assert resistance(300,300,[{"L":.2,"k":2}])["heat_rate"]==0

def test_D2_limits():
    a=lumped(1,1000,10,1,400,300,[0,100,200])
    assert a["T"][1]==pytest.approx(300+100/math.e)
    assert np.all(np.diff(a["T"])<0)
    assert lumped(1,1000,0,1,400,300,[0,1])["T"]==[400,400]
    b=lumped(1,1000,1e-15,1,400,300,[0,100],Qgen=20)
    assert b["T"][-1]==pytest.approx(402)
    with pytest.raises(DomainError):lumped(1,1000,10,1,400,300,[0,1],Lc=1,k=1)
    assert lumped(1,1000,10,1,400,300,[0,1],Lc=1,k=1,acknowledge_biot=True)["warnings"]

def test_D3_robin_and_constant():
    a=slab(1,1,1,1,1,1,300,{"kind":"robin","h":2,"T":400},{"kind":"adiabatic"},.01,[0,.01],method="backward")
    assert a["T"][-1][0]==pytest.approx((300+4)/(1.01))
    assert a["boundary_inward_W"][-1][0]>0
    assert a["residuals"][-1]["passed"]
    b=slab(1,1,5,1,1,1,300,{"kind":"adiabatic"},{"kind":"adiabatic"},.01,[0,.1])
    assert np.allclose(b["T"],300)

def test_D4_equal_inlet_near_equal_capacity():
    a=exchanger(100,100,200,400,300)
    b=exchanger(100,100.000000001,200,400,300)
    assert a["effectiveness"]==pytest.approx(b["effectiveness"],rel=1e-9)
    c=exchanger(100,100,200,300,300)
    assert c["effectiveness"] is None and c["heat_rate"]==0

def test_model_comparison_reference_and_schema():
    from aetherthermo.sdk import run_experiment,compare_runs,Experiment
    from aetherthermo.schema import validate
    a=run_experiment(template("water-if97"))
    exp=template("water-if97").to_dict();exp["parameters"]["fluid"]["backend"]="HEOS"
    b=run_experiment(Experiment.from_dict(exp))
    with pytest.raises(DomainError):compare_runs(a,b)
    comp=compare_runs(a,b,comparison_policy="model_difference")
    assert comp["metrics"]["h"]["difference"] is None and comp["warnings"]
    validate("result",b)
def test_invalid_example_gallery():
    from aetherthermo.examples import INVALID_TEMPLATES
    from aetherthermo.sdk import run_experiment,Experiment
    for name,value in INVALID_TEMPLATES.items():
        try:r=run_experiment(Experiment.from_dict(value))
        except DomainError:continue
        assert not r["qualified"],name

def test_D5_published_steam_and_refrigeration():
    # Borgnakke/Sonntag, Fundamentals of Thermodynamics 7e, Example 11.2;
    # Cengel/Boles 5e Example 11-1. Compare datum-independent work and COP.
    from aetherthermo.cycles import rankine,refrigeration
    from CoolProp.CoolProp import PropsSI
    a=rankine(p_low=10000.,p_high=4000000.,T_high=673.15,eta_p=1.,eta_t=1.)
    assert a["efficiency"]==pytest.approx(.353,abs=.002)
    assert a["net_work"]==pytest.approx(1065500,rel=.005)
    te=PropsSI("T","P",140000.,"Q",1.,"HEOS::R134a")
    tc=PropsSI("T","P",800000.,"Q",0.,"HEOS::R134a")
    b=refrigeration(te,tc,eta_c=1.,mass_flow=.05)
    assert b["COP"]==pytest.approx(3.97,rel=.02)
    assert b["rates"]["heat_in_W"]==pytest.approx(7180,rel=.02)
    assert -b["rates"]["net_work_W"]==pytest.approx(1810,rel=.02)

def test_A2_display_original_roundtrip(tmp_path):
    from aetherthermo.units import parse_state_quantity
    from aetherthermo.sdk import Experiment
    from aetherthermo.storage import save_project
    t,td=parse_state_quantity("T","32 degF")
    p,pd=parse_state_quantity("p","2 bar")
    assert t==pytest.approx(273.15) and p==200000
    e=Experiment("state",{"pair":{"T":t,"p":p}},display={"original_state_quantities":{"T":td,"p":pd}})
    save_project(tmp_path/"display",e)
    assert load_project(tmp_path/"display").to_dict()==e.to_dict()
    assert parse_state_quantity("T","0 degC")[0]==pytest.approx(273.15)
    for x in ("2 bar_g","2 gauge","NaN","-1 Pa"):
        with pytest.raises(DomainError):parse_state_quantity("p",x)

def test_D3_two_grid_sensitivity():
    from aetherthermo.thermal import slab_refinement
    p=dict(L=1,A=1,N=8,k=1,rho=1,cp=1,initial=300,left={"kind":"dirichlet","T":400},right={"kind":"adiabatic"},dt=.001,times=[0,.01,.02])
    result=slab_refinement(p)
    assert result["coarse_N"]==8 and result["fine_N"]==16
    assert result["l2_K"][0]==0 and result["l2_K"][-1]>0
    p["left"]={"kind":"adiabatic"}
    assert max(slab_refinement(p)["max_abs_K"])<1e-8
