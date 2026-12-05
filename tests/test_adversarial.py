import json
import math
import random
from pathlib import Path
import pytest
from hypothesis import given,settings,strategies as st
from aetherthermo.contracts import DomainError,FluidSpec,strict_loads,StateRequest
from aetherthermo.properties import state,sweep
from aetherthermo.units import convert,gauge_to_absolute
from aetherthermo.thermal import slab,exchanger
from aetherthermo.processes import component
from aetherthermo.sdk import Experiment,run_experiment
from aetherthermo.examples import template
from aetherthermo.storage import save_project,load_project,export_bundle,verify_bundle,contained

@settings(max_examples=150,derandomize=True,deadline=None)
@given(st.floats(200,1500,allow_nan=False,allow_infinity=False),st.floats(1000,5e6,allow_nan=False,allow_infinity=False))
def test_ideal_roundtrip(T,p):
    f=FluidSpec();a=state(f,T=T,p=p)
    assert a["h"]-a["u"]==pytest.approx(p*a["v"],rel=1e-10)
    if 200.01<T<1499.99:
        b=state(f,p=p,s=a["s"])
        assert b["T"]==pytest.approx(T,rel=1e-10)

@settings(max_examples=100,derandomize=True)
@given(st.floats(1,10000,allow_nan=False,allow_infinity=False))
def test_temperature_roundtrip(T):
    assert convert(convert(T,"K","degF"),"degF","K")==pytest.approx(T,rel=1e-12,abs=1e-10)

@pytest.mark.parametrize("bad",[True,False,float("nan"),float("inf"),0,-1])
def test_invalid_temperature(bad):
    with pytest.raises(DomainError):state(FluidSpec(),T=bad,p=100000.)

@pytest.mark.parametrize("bad",['{"x":1,"x":2}','{"x":NaN}','{"x":1e999}','{'])
def test_bad_json(bad):
    with pytest.raises(DomainError):strict_loads(bad)

def test_invalid_inputs():
    with pytest.raises(DomainError):FluidSpec(cp=200.)
    with pytest.raises(DomainError):convert(1,"W","J")
    with pytest.raises(DomainError):gauge_to_absolute(-200000,100000)
    with pytest.raises(DomainError):exchanger(0,100,100,400,300)
    with pytest.raises(DomainError):exchanger(100,100,100,300,400)
    a=state(FluidSpec(),T=300.,p=100000.)
    with pytest.raises(DomainError):component(FluidSpec(),a,50000,"compressor")
    with pytest.raises(DomainError):component(FluidSpec(),a,200000,"compressor",0)
    with pytest.raises(DomainError):StateRequest(FluidSpec(),(("T",300.),("T",500.)))

def test_slab_half_cell_stability():
    d={"kind":"dirichlet","T":300}
    with pytest.raises(DomainError):slab(1,1,10,1,1,1,300,d,d,.004,[.01],method="forward")
    with pytest.raises(DomainError):slab(1,1,1,1,1,1,300,d,d,.3,[1],method="forward")
    with pytest.raises(DomainError):slab(1,1,100000,1,1,1,300,d,d,.001,[1])
    a=slab(1,1,1,1,1,1,350,d,d,.1,[.1],method="forward")
    assert a["T"][0][0]==pytest.approx(330)

def test_sweep_masks_and_order():
    f=FluidSpec()
    a=sweep(f,{"p":100000.},"T",[300.,-1.,400.])
    assert a["status"]=="PARTIAL_DOMAIN" and [r["valid"] for r in a["rows"]]==[True,False,True]
    assert a["rows"][1]["state"] is None
    b=sweep(f,{"p":100000.},"T",[200+i for i in range(1001)])
    assert all(r["valid"] for r in b["rows"])
    assert [r["state"]["rho"] for r in b["rows"]]==pytest.approx([100000/(287*(200+i)) for i in range(1001)])

def test_atomic_revision_bundle_and_tamper(tmp_path):
    p=tmp_path/"project with spaces"
    exp=template("otto")
    a=save_project(p,exp)
    before=(p/"project.json").read_bytes()
    with pytest.raises(DomainError):save_project(p,exp,-1)
    assert (p/"project.json").read_bytes()==before
    run=run_experiment(load_project(p))
    assert run["qualified"]
    modified=exp.to_dict();modified["parameters"]["compression_ratio"]=6
    save_project(p,Experiment.from_dict(modified),0)
    new=run_experiment(load_project(p))
    assert new["input_sha256"]!=run["input_sha256"]
    dest=tmp_path/"bundle";export_bundle(run,dest)
    assert verify_bundle(dest)==run
    (dest/"result.json").write_text("{}")
    with pytest.raises(DomainError):verify_bundle(dest)
    with pytest.raises(DomainError):contained(p,"../escape")
    with pytest.raises(TypeError):exp.parameters["compression_ratio"]=9
