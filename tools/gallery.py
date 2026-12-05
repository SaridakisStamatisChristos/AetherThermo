"""Generate compact README SVG from real, qualified SDK output. No simulated plots."""
import math
from pathlib import Path
from html import escape
from aetherthermo.examples import template
from aetherthermo.sdk import run_experiment
from aetherthermo.contracts import digest

def main():
    panels=[]
    for name in ("otto","water-dome","slab-sine","counterflow-exchanger"):
        result=run_experiment(template(name))
        if not result["qualified"]:raise RuntimeError(result["diagnostics"])
        v=result["values"]
        if name=="otto":
            curves=[([(s["v"],s["p"]/1000) for s in leg["path"]],"#5ad4e7") for leg in v["legs"]]
            labels=("Otto · equilibrium P–v","Specific volume (m³/kg)","Pressure (kPa)")
            metric=f"Efficiency {100*v['efficiency']:.2f}%"
        elif name=="water-dome":
            curves=[([(row["state"]["s"]/1000,row["state"]["T"]) for row in v[k]["rows"] if row["valid"]],color) for k,color in (("liquid","#54cce2"),("vapor","#f6aa69"))]
            labels=("Water · IF97 saturation","Entropy (kJ/kg K)","Temperature (K)")
            metric="Liquid / vapor coexistence"
        elif name=="slab-sine":
            curves=[(list(zip(v["x"],v["T"][i])),color) for i,color in ((0,"#f6aa69"),(len(v["times"])//2,"#b6a2f5"),(-1,"#5ad4e7"))]
            labels=("Conservative slab · transient","Cell center (m)","Temperature (K)")
            metric=f"{len(v['x'])} cells · t = 0 to {v['times'][-1]:g} s"
        else:
            pr=v["profile"];curves=[(list(zip(pr["coordinate"],pr[k])),color) for k,color in (("hot_K","#f6aa69"),("cold_K","#5ad4e7"))]
            labels=("Counterflow · exact profile","Normalized conductance","Temperature (K)")
            metric=f"Duty {v['heat_rate']/1000:.3f} kW"
        panels.append((curves,labels,metric,result["input_sha256"]))
    parts=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="780" viewBox="0 0 1200 780" role="img" aria-label="Four computed AetherThermo scientific diagrams">','<rect width="1200" height="780" rx="22" fill="#101a25"/>','<g font-family="system-ui, sans-serif" fill="#eaf4f8">','<text x="35" y="46" font-size="29" font-weight="700">AetherThermo / scientific gallery</text>','<text x="36" y="72" font-size="13" fill="#a5becd">Computed by the installed SDK · SI quantities · CPU · no illustrative data</text>']
    for i,(curves,(title,xlabel,ylabel),metric,sha) in enumerate(panels):
        x0=28+580*(i%2);y0=92+335*(i//2);left=x0+80;right=x0+536;top=y0+72;bottom=y0+260
        pts=[p for arr,_ in curves for p in arr]
        xmin=min(x for x,y in pts);xmax=max(x for x,y in pts);ymin=min(y for x,y in pts);ymax=max(y for x,y in pts)
        dx=xmax-xmin or 1;dy=ymax-ymin or 1
        X=lambda x:left+(right-left)*(x-xmin)/dx
        Y=lambda y:bottom-(bottom-top)*(y-ymin)/dy
        parts += [f'<rect x="{x0}" y="{y0}" width="564" height="316" rx="14" fill="#172737" stroke="#304758"/>',f'<text x="{x0+19}" y="{y0+27}" font-size="19" font-weight="600">{escape(title)}</text>',f'<text x="{x0+19}" y="{y0+47}" font-size="12" fill="#a5becd">{escape(metric)} · {sha[:12]}</text>']
        for j in range(5):
            xx=left+(right-left)*j/4;yy=bottom-(bottom-top)*j/4
            parts.extend([f'<path d="M{xx:.2f} {top}V{bottom} M{left} {yy:.2f}H{right}" stroke="#3b5365" stroke-width=".7"/>',f'<text x="{xx:.2f}" y="{bottom+16}" text-anchor="middle" font-size="11">{xmin+dx*j/4:.3g}</text>',f'<text x="{left-8}" y="{yy+4:.2f}" text-anchor="end" font-size="11">{ymin+dy*j/4:.4g}</text>'])
        parts.extend([f'<text x="{(left+right)/2}" y="{bottom+33}" text-anchor="middle" font-size="12">{escape(xlabel)}</text>',f'<text x="{x0+18}" y="{(top+bottom)/2}" transform="rotate(-90 {x0+18} {(top+bottom)/2})" text-anchor="middle" font-size="12">{escape(ylabel)}</text>'])
        for arr,color in curves:
            coords=" ".join(f"{X(x):.2f},{Y(y):.2f}" for x,y in arr)
            parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.7" stroke-linejoin="round"/>')
    parts.append('</g></svg>')
    svg="".join(parts)
    target=Path("docs/graphics/gallery.svg");target.parent.mkdir(parents=True,exist_ok=True);target.write_text(svg+"\n",encoding="utf-8")
    print("AETHER_GALLERY_SVG_BEGIN"+svg+"AETHER_GALLERY_SVG_END")
if __name__=="__main__":main()
