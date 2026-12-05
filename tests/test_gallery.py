"""Exercise every editable template's parameter effect and invalid inputs."""
import pytest
from aetherthermo.examples import TEMPLATES,template
from aetherthermo.sdk import run_experiment,Experiment
from aetherthermo.contracts import DomainError

CHANGES={
 "ideal-state":("pair","T",310.),"ideal-isotherm":("ratio",1.5),"ideal-polytrope":("n",1.3),
 "ideal-adiabatic":("ratio",.6),"water-if97":("pair","T",310.),"water-saturation":("fixed","p",200000.),
 "co2-heos":("pair","T",330.),"water-dome":("T_K",[310.,330.,350.,400.]),
 "otto":("compression_ratio",9.),"brayton":("pressure_ratio",7.),"rankine":("T_high",720.),
 "refrigeration":("T_cond",315.15),"composite-wall":("T_left",420.),"cylindrical-wall":("T_left",420.),
 "lumped-cooling":("T0",420.),"slab-sine":("k",1.1),"slab-insulated":("k",1.1),
 "counterflow-exchanger":("UA",120.)
}
@pytest.mark.parametrize("name",list(TEMPLATES))
def test_editable_parameter_changes_physics(name):
    exp=template(name);first=run_experiment(exp)
    data=exp.to_dict();change=CHANGES[name]
    if len(change)==2:data["parameters"][change[0]]=change[1]
    else:data["parameters"][change[0]][change[1]]=change[2]
    second=run_experiment(Experiment.from_dict(data))
    assert first["qualified"] and second["qualified"],(name,second["diagnostics"])
    assert first["input_sha256"]!=second["input_sha256"]
    assert first["values"]!=second["values"]

@pytest.mark.parametrize("name,change",[
 ("ideal-isotherm",{"ratio":0.}),("otto",{"compression_ratio":1.}),
 ("rankine",{"p_high":500.}),("refrigeration",{"T_cond":200.}),
 ("counterflow-exchanger",{"UA":-1.}),("slab-sine",{"dt":1.,"method":"forward"})
])
def test_invalid_experiments_not_qualified(name,change):
    data=template(name).to_dict();data["parameters"].update(change)
    r=run_experiment(Experiment.from_dict(data))
    assert not r["qualified"] and r["values"] is None and r["diagnostics"]
