<p align="center"><img src="docs/graphics/banner.svg" alt="AetherThermo" width="100%"></p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-3a9273"></a>
  <img alt="Python 3.11–3.12" src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776ab">
  <img alt="Local CPU" src="https://img.shields.io/badge/runtime-local%20CPU-24788d">
  <a href="https://github.com/SaridakisStamatisChristos/AetherThermo/actions"><img alt="Verification" src="https://img.shields.io/badge/verification-GitHub%20Actions-536c80"></a>
</p>

# AetherThermo

A local, offline-capable scientific laboratory for thermodynamic states, engineering cycles and heat transfer. Compute with CoolProp, NumPy and SciPy; edit, inspect, compare and publish experiments without a cloud service or GPU.

**Version:** 1.0.0 (source-only release). [Final code qualification](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47551074887) passed all four Windows/Ubuntu Python lanes at code commit `ecaa365` (225 tests each, 900 executions); [scoped verification](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47550740506) passed 221 tests. See [release notes](CHANGELOG.md), [acceptance ledger](docs/evidence-ledger.json) and [measured evidence](docs/closure-evidence.md). Source publication is narrower than strict bundled-binary qualification.

## Scientific gallery

![Computed scientific diagrams](docs/graphics/gallery.svg)

The gallery is generated from qualified SDK output by `python tools/gallery.py`, not a mockup. State and heat-transfer arrays are computed locally. See the [CI artifacts](https://github.com/SaridakisStamatisChristos/AetherThermo/actions) for actual browser captures, wheel manifests and test evidence. [Download the actual candidate screenshots and evidence ZIP](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47551074887/artifacts/15946580504).

## What you can do

| Laboratory | Capabilities |
|---|---|
| Properties | Constant-property ideal air, HEOS Water/CO₂/Nitrogen/R134a, IF97 water, bounded flash pairs and masked sweeps |
| Processes | Isothermal, isochoric, isobaric, adiabatic and polytropic paths; first and second laws; pumps, turbines, compressors, heat addition/rejection and throttles |
| Cycles | Otto, Brayton, Rankine and vapor-compression refrigeration; signed duties, work, efficiency/COP and state diagrams |
| Heat transfer | Planar/radial multilayer walls, films/contact resistance, lumped bodies, conservative 1D slab, parallel/counterflow exchanger profiles |
| Workstation | 18 editable experiments, revision history, reference-aware overlays, linked state selection, timeline playback, interactive slab refinement, diagnostic-to-input navigation, negative fixtures, dark/light modes |
| Publishing | SVG, PNG, CSV, NPZ, JSON, H.264 MP4, portrait/landscape, transparent stills, per-frame hashes, media-inclusive verified bundles and schema-verified neutral exchange |

![Architecture](docs/graphics/architecture.svg)

## Install and launch

Requires Python 3.11 or 3.12. FFmpeg and ffprobe are optional for computation, required for video. On Windows (PowerShell):

```powershell
.\install.ps1
.\thermo.ps1
```

On Ubuntu 24.04:

```bash
bash install.sh
bash thermo.sh
```

Open [http://127.0.0.1:8772](http://127.0.0.1:8772). Select a template, edit parameters, run, inspect the frozen result, and export the diagram or data.

### Headless workflow

```bash
aetherthermo doctor --json
aetherthermo examples list
aetherthermo new demo --template otto --out demo
aetherthermo run demo --out result --json
aetherthermo render result --scene cycle-pv --out otto.svg
aetherthermo video result --scene cycle-pv --fps 30 --seconds 2 --out otto.mp4
aetherthermo export result --format bundle --out bundle
aetherthermo verify bundle
```

Use the installed environment's executable (`.venv/bin/aetherthermo` or `.venv\Scripts\aetherthermo.exe`) if it is not activated.

```python
from aetherthermo import FluidSpec, StateRequest, evaluate_state
from aetherthermo.examples import template
from aetherthermo import run_experiment

water = FluidSpec("Water", "IF97", reference_id="provider-default")
state = evaluate_state(StateRequest(water, (("T", 300.0), ("p", 3e6))))
cycle = run_experiment(template("rankine"))
print(state["h"], cycle["values"]["efficiency"])
```

### Offline installation

On a connected machine with matching OS, architecture and Python minor version:

```bash
python tools/wheelhouse.py wheelhouse --extras studio
```

Transfer the complete wheelhouse, set `AETHER_WHEELHOUSE` to its absolute path, and use the native installer. The generated lock specifies every wheel hash and installation uses no index. No network is needed for runtime computation. You can also pass the wheelhouse explicitly: `bash install.sh --wheelhouse /path/to/wheelhouse` or `./install.ps1 -Wheelhouse C:\\wheelhouse`. An unrelated existing virtual environment is never overwritten.

### Recovery

`aetherthermo recover demo` lists validated project checkpoints; `aetherthermo recover demo --out recovered` copies the last valid previous revision to a **new** project, leaving original bytes untouched.

### Further headless workflows

```bash
aetherthermo state --fluid ideal::Air --pair 'T=32 degF,p=2 bar'
aetherthermo migrate old-experiment.json --out migrated
aetherthermo new slab --template slab-sine --out slab
aetherthermo convergence slab
aetherthermo render result --scene cycle-pv --width 1080 --height 1920 --transparent --out portrait.png
```

Render and video commands return JSON manifests; save stdout to a file to supply `aetherthermo export result --out media-bundle --media portrait.png=portrait-manifest.json`. Comparison uses the same canonical SI values; incompatible reference conventions are explicitly flagged. The slab convergence command and browser's Compare two grid resolutions button compare coarse and fine cell averages and report sensitivity, not certified discretization error. Neutral ecosystem exchange is available via `aetherthermo neutral-export result --consumer MathStudio --out packet.json` and `aetherthermo neutral-verify packet.json`. Native adapter compatibility is not claimed.

## Scientific integrity

Inputs use absolute SI units; heat into a system and work out of a system are positive. Exact equilibrium paths are distinguished from schematic irreversible component connectors. Unknown entropy production and unsupported properties stay null; invalid sweep rows are masked. Temperature fields use actual cell centers and output times. The engineering models are bounded and illustrative, not certified equipment-design tools.

## Development and evidence

```bash
python -m pip install '.[studio,test]'
python -m pytest -q
```

The [master handoff](docs/Master-Implementation-Handoff.md) preserves A–L. [Evidence ledger](docs/evidence-ledger.json) · [Failure and repair log](docs/failures.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Scientific references](docs/reference-sources.md). G–L remain future expansion, not advertised functionality. No unmeasured speedup or unsupported readiness claims.

## License

Original code: [MIT](LICENSE). [Third-party notices](THIRD_PARTY_NOTICES.md) and upstream terms apply separately. No proprietary REFPROP dependency. Release assets are source only; generate a platform-specific wheelhouse locally if needed.
