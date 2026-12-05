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
