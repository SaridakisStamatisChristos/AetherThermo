"""Command-line entrypoint, no studio import on kernel paths."""
import argparse
import sys
import json
from pathlib import Path
from .contracts import DomainError,canonical
from .sdk import run_experiment,available_capabilities,compare_runs,Experiment
from .examples import TEMPLATES,template
from .storage import save_project,load_project,export_bundle,verify_bundle,read_json,atomic_write

def emit(data):print(canonical(data).decode())
def result_at(path):
    p=Path(path)
    return read_json(p/"result.json" if p.is_dir() else p)
def main(argv=None):
    p=argparse.ArgumentParser(prog="aetherthermo")
    sp=p.add_subparsers(dest="cmd",required=True)
    def cmd(name):
        s=sp.add_parser(name);s.add_argument("--json",action="store_true");return s
    cmd("doctor")
    s=cmd("examples");s.add_argument("action",choices=["list","invalid"])
    s=cmd("new");s.add_argument("name");s.add_argument("--template",required=True);s.add_argument("--out",required=True)
    s=cmd("validate");s.add_argument("project")
    s=cmd("state");s.add_argument("--fluid",default="ideal::Air");s.add_argument("--pair",required=True)
    s=cmd("run");s.add_argument("project");s.add_argument("--out");s.add_argument("--allow-partial",action="store_true")
    s=cmd("convergence");s.add_argument("project")
    s=cmd("compare");s.add_argument("a");s.add_argument("b");s.add_argument("--model-difference",action="store_true")
    for name in ("render","video"):
        s=cmd(name);s.add_argument("result");s.add_argument("--scene",default="auto");s.add_argument("--out",required=True)
        s.add_argument("--width",type=int,default=1600);s.add_argument("--height",type=int,default=900);s.add_argument("--transparent",action="store_true");s.add_argument("--theme",choices=["dark","light"],default="dark")
        if name=="video":s.add_argument("--fps",type=int,default=24);s.add_argument("--seconds",type=int,default=3)
        else:s.add_argument("--format",choices=["png","svg"])
    s=cmd("export");s.add_argument("result");s.add_argument("--format",default="bundle");s.add_argument("--out",required=True);s.add_argument("--media",action="append",default=[],help="PATH=MANIFEST_JSON")
    s=cmd("verify");s.add_argument("bundle")
    s=cmd("neutral-export");s.add_argument("result");s.add_argument("--consumer",required=True,choices=["Grid","MathStudio","Scholar","Physics","Fluid"]);s.add_argument("--out",required=True)
    s=cmd("neutral-verify");s.add_argument("packet")
    s=cmd("recover");s.add_argument("project");s.add_argument("--out")
    s=cmd("migrate");s.add_argument("source");s.add_argument("--out",required=True)
    s=cmd("serve");s.add_argument("--host",default="127.0.0.1");s.add_argument("--port",type=int,default=8772);s.add_argument("--workspace",default="workspace")
    a=p.parse_args(argv)
    try:
        if a.cmd=="doctor":emit(available_capabilities());return 0
        if a.cmd=="examples":
            from .examples import INVALID_TEMPLATES
            emit(list(TEMPLATES) if a.action=="list" else INVALID_TEMPLATES);return 0
        if a.cmd=="new":emit(save_project(a.out,template(a.template)));return 0
        if a.cmd=="validate":emit({"valid":True,"experiment":load_project(a.project).to_dict()});return 0
        if a.cmd=="state":
            backend,name=a.fluid.split("::")
            from .contracts import FluidSpec
            FluidSpec(name,backend,reference_id="air-demo-300K" if backend=="ideal" else "provider-default")
            from .units import parse_state_quantity
            pair={};display={}
            for item in a.pair.split(","):
                k,v=item.split("=")
                if k in pair:raise DomainError("duplicate property")
                pair[k],display[k]=parse_state_quantity(k,v)
            e=Experiment("state",{"fluid":{"id":name,"backend":backend,"reference_id":"air-demo-300K" if backend=="ideal" else "provider-default"},"pair":pair},display={"original_state_quantities":display})
            result=run_experiment(e)
        elif a.cmd=="run":
            result=run_experiment(load_project(a.project))
            if a.out:
                path=Path(a.out);path.mkdir(parents=True,exist_ok=False);atomic_write(path/"result.json",canonical(result))
        elif a.cmd=="convergence":
            from .thermal import slab_refinement
            exp=load_project(a.project)
            if exp.kind!="slab":raise DomainError("slab convergence requires a slab project")
            emit(slab_refinement(exp.to_dict()["parameters"]));return 0
        elif a.cmd=="compare":emit(compare_runs(result_at(a.a),result_at(a.b),comparison_policy="model_difference" if a.model_difference else "strict"));return 0
        elif a.cmd in ("render","video"):
            from .render import render_scene,video,SceneSpec
            scene=SceneSpec(a.scene,a.width,a.height,theme=a.theme,transparent=a.transparent)
            if a.cmd=="render" and a.format and Path(a.out).suffix!="."+a.format:raise DomainError("format and extension differ")
            emit(render_scene(result_at(a.result),scene,a.out) if a.cmd=="render" else video(result_at(a.result),scene,a.out,a.fps,a.seconds));return 0
        elif a.cmd=="export":
            media={}
            for item in a.media:
                path,manifest=item.split("=",1);media[Path(path).name]={"path":path,"manifest":read_json(manifest)}
            emit(export_bundle(result_at(a.result),a.out,format=a.format,media=media));return 0
        elif a.cmd=="neutral-export":
            from .exchange import neutral_exchange,verify_neutral
            packet=neutral_exchange(result_at(a.result),a.consumer);verify_neutral(packet)
            if Path(a.out).exists():raise DomainError("neutral packet destination exists","CONFLICT")
            atomic_write(a.out,canonical(packet));emit({"sha256":packet["result_sha256"],"native_adapter":"unverified"});return 0
        elif a.cmd=="neutral-verify":
            from .exchange import verify_neutral
            result=verify_neutral(read_json(a.packet));emit({"verified":True,"input_sha256":result["input_sha256"]});return 0
        elif a.cmd=="verify":emit({"verified":True,"input_sha256":verify_bundle(a.bundle)["input_sha256"]});return 0
        elif a.cmd=="migrate":
            from .storage import migrate_project
            emit(migrate_project(a.source,a.out));return 0
        elif a.cmd=="recover":
            from .storage import recovery_inventory,recover_project
            emit(recover_project(a.project,a.out) if a.out else recovery_inventory(a.project));return 0
        elif a.cmd=="serve":
            if a.host!="127.0.0.1":raise DomainError("loopback only")
            from .studio import serve
            serve(a.workspace,a.port);return 0
        emit(result)
        if result["qualified"] or (result["status"]=="PARTIAL_DOMAIN" and getattr(a,"allow_partial",False)):return 0
        if result["status"]=="UNSUPPORTED_MODEL":return 4
        if result["status"] in ("NUMERICAL_FAILURE","NOT_QUALIFIED"):return 3
        if result["status"]=="RESOURCE_LIMIT":return 5
        if result["status"]=="CANCELLED":return 130
        return 2
    except KeyboardInterrupt:return 130
    except ImportError as exc:
        print(str(exc),file=sys.stderr);return 4
    except DomainError as exc:
        print(str(exc),file=sys.stderr);return {"UNSUPPORTED_MODEL":4,"RESOURCE_LIMIT":5,"NUMERICAL_FAILURE":3,"NOT_QUALIFIED":3,"CANCELLED":130}.get(exc.code,2)
    except (ValueError,KeyError,TypeError) as exc:
        print(str(exc),file=sys.stderr);return 2
    except OSError as exc:
        print(str(exc),file=sys.stderr);return 5
if __name__=="__main__":sys.exit(main())
