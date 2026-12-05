import io
import json
import threading
import zipfile
import numpy as np
import pytest
from aetherthermo.contracts import DomainError,strict_loads,canonical
from aetherthermo.examples import template,TEMPLATES
from aetherthermo.sdk import Experiment,run_experiment
from aetherthermo.schema import validate
from aetherthermo.storage import atomic_write,save_project,load_project,export_bundle,verify_bundle
from aetherthermo.exchange import encode_arrays,decode_arrays,neutral_exchange

@pytest.mark.parametrize("name",list(TEMPLATES))
def test_schema_roundtrip(name):
    exp=template(name);raw=canonical(exp.to_dict())
    assert canonical(Experiment.from_dict(strict_loads(raw)).to_dict())==raw

@pytest.mark.parametrize("data",[
 {"kind":"otto","parameters":{"not_real":1}},
 {"kind":"otto","parameters":{"T1":True}},
 {"kind":"state","parameters":{"pair":{"T":300}}},
 {"kind":"state","parameters":{"pair":{"T":300,"p":1e5,"s":0}}},
 {"kind":"otto","parameters":{},"schema_version":"2.0"},
])
def test_schema_rejections(data):
    with pytest.raises(DomainError):Experiment.from_dict(data)

def test_masked_binary64_roundtrip(tmp_path):
    a=np.linspace(-10,10,10000);m=np.ones(10000,dtype=bool);m[::13]=False;a[~m]=0
    data,meta=encode_arrays({"temperature":(a,m,"K")})
    p=tmp_path/"a.npz";atomic_write(p,data)
    result=decode_arrays(p)
    assert np.array_equal(result["temperature"][0],a)
    assert np.array_equal(result["temperature"][1],m)
    assert meta["temperature"]["units"]=="K"
    with pytest.raises(DomainError):encode_arrays({"x":(np.array([object()]),[True],"1")})

def test_adversarial_zip(tmp_path):
    p=tmp_path/"bad.npz"
    with zipfile.ZipFile(p,"w") as z:z.writestr("../escape.npy",b"bad")
    with pytest.raises(DomainError):decode_arrays(p)
    np.savez(p,x=np.array([{"unsafe":1}],dtype=object),x__valid=np.array([True]))
    with pytest.raises(DomainError):decode_arrays(p)

def test_atomic_fault_and_concurrent_save(tmp_path,monkeypatch):
    import aetherthermo.storage as storage
    p=tmp_path/"project";e=template("otto")
    save_project(p,e);old=(p/"project.json").read_bytes()
    actual=storage.atomic_write
    def fail(path,data):
        if path.name=="project.json":raise OSError("injected write fault")
        actual(path,data)
    monkeypatch.setattr(storage,"atomic_write",fail)
    with pytest.raises(OSError):save_project(p,e,0)
    assert (p/"project.json").read_bytes()==old
    monkeypatch.setattr(storage,"atomic_write",actual)
    outcomes=[]
    def save():
        try:save_project(p,e,0);outcomes.append("ok")
        except DomainError:outcomes.append("conflict")
    a,b=threading.Thread(target=save),threading.Thread(target=save)
    a.start();b.start();a.join();b.join()
    assert sorted(outcomes)==["conflict","ok"]

def test_neutral_bundle(tmp_path):
    result=run_experiment(template("slab-insulated"))
    target=tmp_path/"bundle";manifest=export_bundle(result,target)
    assert set(manifest["files"])=={"result.json","arrays.npz","table.csv"}
    assert verify_bundle(target)==result
    for name in ("Grid","MathStudio","Scholar","Physics","Fluid"):
        assert neutral_exchange(result,name)["native_adapter"]=="unverified"
