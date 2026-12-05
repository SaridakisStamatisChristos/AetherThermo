"""Acceptance of published results, actual CLI executable and recovery failures."""
import copy
import json
import shutil
import subprocess
from pathlib import Path
import pytest
from aetherthermo.contracts import DomainError,canonical
from aetherthermo.examples import TEMPLATES,template
from aetherthermo.sdk import Experiment,run_experiment
from aetherthermo.schema import validate
from aetherthermo.storage import save_project,migrate_project,recover_project,contained

@pytest.mark.parametrize("name",list(TEMPLATES))
def test_result_shape_and_malformed_payload(name):
    result=run_experiment(template(name))
    assert result["qualified"]
    validate("result",result)
    bad=copy.deepcopy(result)
    bad["values"].clear()
    with pytest.raises(DomainError):validate("result",bad)
    bad=copy.deepcopy(result)
    bad["model_id"]="state" if result["model_id"]!="state" else "slab"
    with pytest.raises(DomainError):validate("result",bad)

def test_result_component_and_mask_contract():
    e=Experiment("steady_component",{"pair":{"T":300,"p":1e5},"p_out":2e5,"kind":"compressor","mass_flow":2.})
    r=run_experiment(e);assert r["qualified"];validate("result",r)
    r=run_experiment(template("ideal-state"))
    r["values"]["Q"]=None;r["values"]["property_status"]["Q"]="VALID"
    with pytest.raises(DomainError):validate("result",r)

def test_installed_cli_contract(tmp_path):
    exe=shutil.which("aetherthermo");assert exe
    cwd=tmp_path/"clean path with spaces";cwd.mkdir()
    def call(*args):return subprocess.run([exe,*map(str,args)],cwd=cwd,text=True,capture_output=True,timeout=60)
    assert call("--help").returncode==0
    doctor=call("doctor","--json");assert doctor.returncode==0 and json.loads(doctor.stdout)["core_ready"]
    src=cwd/"valid project.json";src.write_bytes(canonical(template("otto").to_dict()))
    valid=call("validate",src,"--json");assert valid.returncode==0 and json.loads(valid.stdout)["valid"]
    src.write_text('{"kind":"otto","kind":"slab"}',encoding="utf-8")
    assert call("validate",src).returncode==2
    src.write_text('{"kind":"state","parameters":{"pair":{"T":-1,"p":100000}}}',encoding="utf-8")
    # Validate is structural and never evaluates a thermodynamic state.
    assert call("validate",src).returncode==0
    bad=call("run",src,"--json");assert bad.returncode==2 and not json.loads(bad.stdout)["qualified"]
    assert call("state","--fluid","REFPROP::Water","--pair","T=300,p=100000").returncode==4
    unsupported=call("state","--pair","T=300,h=1000");assert unsupported.returncode==4
    assert call("validate",cwd/"missing.json").returncode==5

def test_recovery_and_migration_interrupted(tmp_path,monkeypatch):
    import aetherthermo.storage as storage
    source=tmp_path/"original";e=template("otto")
    save_project(source,e);save_project(source,e,0)
    old=(source/"project.previous.json").read_bytes()
    legacy=tmp_path/"legacy.json";legacy.write_bytes(canonical(e.to_dict()))
    actual=storage.atomic_write
    def fail(path,data):
        if Path(path).name in ("recovery.json","migration.json"):raise OSError("injected final manifest fault")
        actual(path,data)
    monkeypatch.setattr(storage,"atomic_write",fail)
    for fn,arg,name in ((recover_project,source,"recovered"),(migrate_project,legacy,"migrated")):
        dest=tmp_path/name
        with pytest.raises(OSError):fn(arg,dest)
        assert not dest.exists()
    assert (source/"project.previous.json").read_bytes()==old
    assert legacy.read_bytes()==canonical(e.to_dict())
    assert not list(tmp_path.glob(".thermo-*"))

def test_link_escape(tmp_path):
    root=tmp_path/"root";root.mkdir();outside=tmp_path/"outside";outside.mkdir()
    link=root/"alias"
    try:link.symlink_to(outside,target_is_directory=True)
    except OSError:
        if __import__("sys").platform!="win32":raise
        # Windows directory junction does not require developer mode.
        subprocess.run(["cmd","/c","mklink","/J",str(link),str(outside)],check=True,capture_output=True)
    try:
        with pytest.raises(DomainError):contained(root,"alias/data.json")
    finally:
        if link.is_symlink():link.unlink()
        else:link.rmdir()

@pytest.mark.parametrize("consumer",["Grid","MathStudio","Scholar","Physics","Fluid"])
def test_neutral_exchange_contract(consumer):
    from aetherthermo.exchange import neutral_exchange,verify_neutral
    r=run_experiment(template("water-saturation"))
    packet=neutral_exchange(r,consumer)
    assert verify_neutral(packet)==r
    for key,value in (("pressure_basis","gauge"),("schema_version","2.0"),("result_sha256","0"*64)):
        bad=copy.deepcopy(packet);bad[key]=value
        with pytest.raises(DomainError):verify_neutral(bad)
    if consumer!="Scholar":
        bad=copy.deepcopy(packet)
        table=bad["payload"]["plot_samples" if consumer=="MathStudio" else "quantities"]
        first=next(iter(table));table[first]["unit"]="wrong"
        with pytest.raises(DomainError):verify_neutral(bad)
        bad=copy.deepcopy(packet)
        table=bad["payload"]["plot_samples" if consumer=="MathStudio" else "quantities"]
        first=next(iter(table));table[first]["valid"][0]=not table[first]["valid"][0]
        with pytest.raises(DomainError):verify_neutral(bad)


def test_exchange_energy_basis_and_invalid_state(tmp_path):
    from aetherthermo.exchange import arrays_from_result,export_result,verify_result,neutral_exchange,verify_neutral
    r=run_experiment(Experiment("steady_component",{"pair":{"T":300,"p":1e5},"p_out":2e5,"kind":"compressor","mass_flow":2.}))
    assert r["qualified"]
    a=arrays_from_result(r)
    assert a["heat"][2]==a["work"][2]=="J/kg"
    assert a["work_W"][2]=="W" and a["mass_flow_kg_s"][2]=="kg/s"
    assert a["work_W"][0][0]==pytest.approx(2*a["work"][0][0])
    export_result(r,tmp_path/"component");assert verify_result(tmp_path/"component")==r
    assert verify_neutral(neutral_exchange(r,"Physics"))==r
    closed=run_experiment(Experiment("closed_process",{"T":300,"p":1e5,"ratio":2.,"kind":"isothermal","mass":3.}))
    assert closed["qualified"]
    a=arrays_from_result(closed)
    assert a["heat"][2]==a["work"][2]=="J" and a["specific_work"][2]=="J/kg"
    assert a["work"][0][0]==pytest.approx(3*a["specific_work"][0][0])
    invalid=run_experiment(Experiment("state",{"pair":{"T":-1,"p":1e5}}))
    assert not invalid["qualified"] and arrays_from_result(invalid)=={}
    export_result(invalid,tmp_path/"invalid");assert verify_result(tmp_path/"invalid")==invalid
