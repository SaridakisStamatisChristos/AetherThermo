import math
import numpy as np
import pytest
from aetherthermo.contracts import FluidSpec,DomainError,NumericalPolicy
from aetherthermo.units import Quantity,convert_array,molar_to_mass,mass_to_molar
from aetherthermo.properties import state
from aetherthermo.processes import closed_balance,steady_balance,closed_process,component
from aetherthermo.thermal import resistance,slab
from aetherthermo.examples import template
from aetherthermo.sdk import run_experiment
def test_quantity_and_array():
    assert Quantity(32,"degF").to("K").value==pytest.approx(273.15)
    assert np.allclose(convert_array([0,100],"degC","K"),[273.15,373.15])
    assert molar_to_mass(mass_to_molar(123,.028),.028)==pytest.approx(123)
    with pytest.raises(DomainError):convert_array([True,10],"K","degC")
    with pytest.raises(DomainError):convert_array([0,10],"K","degC")
def test_motion_balance():
    assert closed_balance(100,300,100,delta_ke=50,delta_pe=50)["energy"]["passed"]
    s=state(FluidSpec(),T=300,p=1e5)
    assert steady_balance([(2,s)],[(2,s)],heat=100,inlet_motion=[(0,0)],outlet_motion=[(10,0)])["energy"]["passed"]
    assert not steady_balance([(2,s)],[(2,s)],heat=100)["energy"]["passed"]
    a=closed_process(FluidSpec(),300,1e5,2,mass=3)
    assert a["specific"]["work"]*3==pytest.approx(a["work"])
def test_cylinder_film_areas_and_slab_flux():
    a=resistance(400,300,[{"ri":.1,"ro":.2,"k":2}],geometry="cylinder",length=3,h_left=10,h_right=20)
    expected=1/(10*2*math.pi*.1*3)+math.log(2)/(2*math.pi*2*3)+1/(20*2*math.pi*.2*3)
    assert a["heat_rate"]==pytest.approx(100/expected)
    assert a["heat_flux"][1][0]==pytest.approx(2*a["heat_flux"][1][1])
    b=slab(1,1,5,1,1,1,[310,330,350,370,390],{"kind":"dirichlet","T":300},{"kind":"dirichlet","T":400},.001,[0,.02],method="forward")
    assert b["T"][-1]==pytest.approx([310,330,350,370,390],abs=1e-8)
    assert b["interface_plus_x_W"][-1]==pytest.approx([-100]*4)
def test_policy_and_cooperative_cancellation():
    a=run_experiment(template("ideal-state"));b=run_experiment(template("ideal-state"),policy=NumericalPolicy(1e-9,1e-7))
    assert a["input_sha256"]==b["input_sha256"] and a["fingerprint"]!=b["fingerprint"]
    calls=[]
    def cancel():calls.append(1);return len(calls)>5
    c=run_experiment(template("slab-sine"),cancel=cancel)
    assert c["status"]=="CANCELLED" and c["values"] is None

def test_recovery_keeps_original_and_recreates_checkpoint(tmp_path):
    from aetherthermo.storage import save_project,recovery_inventory,recover_project,load_project
    from aetherthermo.sdk import Experiment
    root=tmp_path/"original";a=template("otto");save_project(root,a)
    data=a.to_dict();data["parameters"]["compression_ratio"]=9
    save_project(root,Experiment.from_dict(data),0)
    (root/"project.json").write_text("interrupted")
    assert recovery_inventory(root)[0]["valid"] is False
    dest=tmp_path/"recovered";rec=recover_project(root,dest)
    assert rec["source_revision"]==0 and load_project(dest).to_dict()==a.to_dict()
    assert (root/"project.json").read_text()=="interrupted"
    with pytest.raises(DomainError):recover_project(root,dest)

@pytest.mark.parametrize("ch,cc,config",[(100,100,"counterflow"),(200,100,"counterflow"),(100,200,"counterflow"),(200,100,"parallel")])
def test_exact_exchanger_profiles(ch,cc,config):
    from scipy.integrate import solve_ivp
    from aetherthermo.thermal import exchanger
    a=exchanger(ch,cc,100,400,300,config);p=a["profile"]
    start=[400,300 if config=="parallel" else a["T_cold_out"]]
    sign=1 if config=="parallel" else -1
    ref=solve_ivp(lambda _,y:[-100*(y[0]-y[1])/ch,sign*100*(y[0]-y[1])/cc],[0,1],start,t_eval=p["coordinate"],rtol=1e-11,atol=1e-10)
    assert np.allclose(p["hot_K"],ref.y[0],rtol=1e-9)
    assert np.allclose(p["cold_K"],ref.y[1],rtol=1e-9)
    assert all(r["passed"] for r in a["residuals"])

# Individual published numerical facts, not reproduced tables.
# Yan (2022), Introduction to Engineering Thermodynamics, A2/C2/D2:
# NIST SRD69-derived specific volumes. Only v is compared to avoid
# enthalpy/entropy reference mismatches. NBS TN129 (1962), printed p.31,
# 1 atm isobar, 300 K: 878.540 cm³/g -> 0.878540 m³/kg.
@pytest.mark.parametrize("fluid,T,p,v,rtol",[
    ("Water",423.15,100000.,1.93665,2e-4),
    ("CO2",293.15,400000.,.13551,2e-4),
    ("R134a",293.15,100000.,.233731,2e-4),
    ("Nitrogen",300.,101325.,.878540,2e-3),
])
def test_published_heos_volume(fluid,T,p,v,rtol):
    actual=state(FluidSpec(fluid,"HEOS",reference_id="provider-default"),T=T,p=p)
    assert actual["v"]==pytest.approx(v,rel=rtol)

def test_direct_provider_cycles():
    from CoolProp.CoolProp import PropsSI
    from aetherthermo.cycles import rankine,refrigeration
    r=rankine();s=r["states"];f="IF97::Water"
    # Independent provider calls, including the backward-correlation model
    # discrepancy (not the same bracketed flash implementation).
    h1=PropsSI("H","P",1e4,"Q",0,f);s1=PropsSI("S","P",1e4,"Q",0,f)
    h2=h1+(PropsSI("H","P",3e6,"S",s1,f)-h1)/.85
    h3=PropsSI("H","P",3e6,"T",700,f);s3=PropsSI("S","P",3e6,"T",700,f)
    h4=h3-.85*(h3-PropsSI("H","P",1e4,"S",s3,f))
    assert [a["h"] for a in s]==pytest.approx([h1,h2,h3,h4],rel=2e-3)
    assert r["efficiency"]==pytest.approx((h3-h4-h2+h1)/(h3-h2),rel=2e-3)
    c=refrigeration();f="HEOS::R134a";pe=PropsSI("P","T",263.15,"Q",1,f);pc=PropsSI("P","T",313.15,"Q",0,f)
    h1=PropsSI("H","P",pe,"Q",1,f);s1=PropsSI("S","P",pe,"Q",1,f)
    h2=h1+(PropsSI("H","P",pc,"S",s1,f)-h1)/.8;h3=PropsSI("H","P",pc,"Q",0,f)
    assert c["COP"]==pytest.approx((h1-h3)/(h2-h1),rel=1e-6)
    assert refrigeration(eta_c=.9)["COP"]>c["COP"]
    assert rankine(eta_t=.9)["efficiency"]>r["efficiency"]

def test_component_approximation_and_noop():
    f=FluidSpec("Water","IF97",reference_id="provider-default")
    a=state(f,T=300.,p=1e5)
    b=component(f,a,2e6,"pump",eta=.8,pump_model="incompressible")
    assert -b["work"]==pytest.approx(a["v"]*(2e6-1e5)/.8,rel=1e-8)
    assert b["approximation_delta_h"] is not None
    c=component(FluidSpec(),state(FluidSpec(),T=300.,p=1e5),1e5,"heater",T_out=300.)
    assert c["heat"]==0 and c["balance"]["energy"]["passed"]

def test_missing_coolprop_no_fallback(monkeypatch):
    import builtins
    old=builtins.__import__
    def deny(name,*args,**kwargs):
        if name.startswith("CoolProp"):raise ImportError("injected missing backend")
        return old(name,*args,**kwargs)
    monkeypatch.setattr(builtins,"__import__",deny)
    result=run_experiment(template("water-if97"))
    assert result["status"]=="UNSUPPORTED_MODEL" and not result["qualified"]
    assert run_experiment(template("ideal-state"))["qualified"]

def test_partial_cli_exit_and_display_reopen(tmp_path):
    import subprocess,sys,json
    from aetherthermo.storage import save_project,load_project
    from aetherthermo.sdk import Experiment
    data=template("water-saturation").to_dict()
    data["parameters"]["values"]=[0.,.5,1.1,1.]
    data["display"]={"pressure":"bar","temperature":"degC"}
    exp=Experiment.from_dict(data);root=tmp_path/"space here";save_project(root,exp)
    assert load_project(root).to_dict()==exp.to_dict()
    cmd=[sys.executable,"-m","aetherthermo.cli","run",str(root),"--json"]
    a=subprocess.run(cmd,capture_output=True,text=True)
    b=subprocess.run(cmd+["--allow-partial"],capture_output=True,text=True)
    assert a.returncode==2 and b.returncode==0
    assert [r["valid"] for r in json.loads(b.stdout)["values"]["rows"]]==[True,True,False,True]

def test_cycle_explicit_reservoir_and_rate_contracts():
    from aetherthermo.cycles import otto,brayton,refrigeration
    a=otto(reservoirs={"hot_K":1500.,"cold_K":290.})
    assert a["reservoir_check"]["entropy_generation_J_kg_K"]>=0
    assert a["rates"] is None
    with pytest.raises(DomainError):otto(reservoirs={"hot_K":400.,"cold_K":300.})
    b=brayton(mass_flow=2.)
    assert b["rates"]["net_work_W"]==2*b["net_work"]
    c=refrigeration(mass_flow=.5,reservoirs={"hot_K":320.,"cold_K":250.})
    assert c["COP"]<=c["reservoir_check"]["limit"]
    assert c["rates"]["heat_in_W"]==.5*c["heat_in"]

def test_public_scene_does_not_import_renderer():
    import subprocess,sys
    cmd="from aetherthermo import SceneSpec; import sys; assert SceneSpec().width==1600; assert 'matplotlib' not in sys.modules"
    subprocess.run([sys.executable,"-c",cmd],check=True)
