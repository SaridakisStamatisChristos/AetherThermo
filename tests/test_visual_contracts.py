"""Inspect actual artist data, masks, bounds, and publication dimensions."""
import numpy as np
import pytest
import matplotlib.pyplot as plt
from aetherthermo.examples import template
from aetherthermo.sdk import run_experiment,Experiment
from aetherthermo.render import plot,SceneSpec,render_scene

@pytest.mark.parametrize("kind",["otto","brayton","rankine","refrigeration"])
@pytest.mark.parametrize("scene_kind,x,y", [("cycle-pv","v","p"),("cycle-ts","s","T"),("cycle-ph","h","p")])
def test_cycle_artist_coordinates(kind,scene_kind,x,y):
    r=run_experiment(template(kind));v=r["values"]
    fig=plot(r,SceneSpec(scene_kind,1600,900))
    try:
        ax=fig.axes[0]
        assert len(ax.lines)==len(v["legs"])
        for line,leg in zip(ax.lines,v["legs"]):
            points=leg.get("path",[leg["inlet"],leg["outlet"]])
            assert np.array_equal(line.get_xdata(),[s[x] for s in points])
            assert np.array_equal(line.get_ydata(),[s[y] for s in points])
            assert (line.get_linestyle()=="--")==("path" not in leg)
        assert np.allclose(ax.collections[0].get_offsets(),[[s[x],s[y]] for s in v["states"]])
        assert all(any(a.get_text()==str(i+1) for a in ax.texts) for i in range(4))
        fig.canvas.draw()
        renderer=fig.canvas.get_renderer()
        for artist in [ax.xaxis.label,ax.yaxis.label,ax.get_legend()]:
            bbox=artist.get_window_extent(renderer)
            assert bbox.x0>=-1 and bbox.y0>=-1 and bbox.x1<=fig.bbox.x1+1 and bbox.y1<=fig.bbox.y1+1
    finally:plt.close(fig)

@pytest.mark.parametrize("kind",["otto","brayton","rankine","refrigeration"])
def test_portrait_cycle_artifact(kind,tmp_path):
    from PIL import Image
    r=run_experiment(template(kind));p=tmp_path/(kind+".png")
    render_scene(r,SceneSpec("cycle-ph",1080,1920),p)
    with Image.open(p) as im:assert im.size==(1080,1920)
    import os,shutil
    if os.environ.get("AETHER_SCREENSHOTS"):
        from pathlib import Path
        evidence=Path(os.environ["AETHER_SCREENSHOTS"]);evidence.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,evidence/("portrait-"+kind+".png"))
    fig=plot(r,SceneSpec("cycle-ph",1080,1920))
    try:
        fig.canvas.draw();ax=fig.axes[0]
        for artist in [ax.xaxis.label,ax.yaxis.label,ax.get_legend()]:
            b=artist.get_window_extent(fig.canvas.get_renderer())
            assert b.x0>=-1 and b.y0>=-1 and b.x1<=fig.bbox.x1+1 and b.y1<=fig.bbox.y1+1
    finally:plt.close(fig)

def test_partial_sweep_gap_and_constant_field():
    e=Experiment("sweep",{"fixed":{"p":1e5},"axis":"T","values":[300,-1,400]})
    r=run_experiment(e);fig=plot(r)
    try:
        y=fig.axes[0].lines[0].get_ydata();assert np.isfinite(y[[0,2]]).all() and np.isnan(y[1])
    finally:plt.close(fig)
    exp=template("slab-insulated").to_dict();exp["parameters"]["initial"]=300
    r=run_experiment(exp);fig=plot(r)
    try:
        mesh=fig.axes[0].collections[0]
        assert np.allclose(mesh.get_array(),300) and mesh.norm.vmin<mesh.norm.vmax
        assert fig.axes[1].get_ylabel()=="Temperature (K)"
        assert np.allclose(mesh.get_coordinates()[0,:,0],r["values"]["edges"])
    finally:plt.close(fig)

def test_otto_work_integral_and_escaped_title(tmp_path):
    e=template("otto").to_dict()
    e["title"]="<script>alert(1)</script>"
    r=run_experiment(Experiment.from_dict(e))
    v=r["values"]
    work=sum(np.trapezoid([s["p"] for s in leg["path"]],[s["v"] for s in leg["path"]]) for leg in v["legs"])
    assert work==pytest.approx(v["net_work"],rel=.004)
    path=tmp_path/"figure.svg";render_scene(r,SceneSpec("cycle-pv"),path)
    from xml.etree import ElementTree as ET
    root=ET.parse(path).getroot()
    assert not any(n.tag.rsplit("}",1)[-1]=="script" for n in root.iter())
