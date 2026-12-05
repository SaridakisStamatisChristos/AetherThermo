# AetherThermo

Local-first thermodynamics and heat-transfer laboratory. **Development candidate, not qualified v1.0.**

Python 3.11/3.12 · NumPy · SciPy · CoolProp · CPU-only · Windows and Ubuntu targets.

## Start

```bash
bash install.sh
bash thermo.sh
```

On Windows use PowerShell: `./install.ps1` then `./thermo.ps1`. Open http://127.0.0.1:8772.

```bash
aetherthermo doctor --json
aetherthermo examples list
aetherthermo new demo --template otto --out demo
aetherthermo run demo --out result --json
aetherthermo render result --scene cycle-ts --out otto.svg
```

Install FFmpeg and ffprobe separately to enable MP4; no automatic binary download. Runtime calculations are local, but installation requires package access or a prepared wheelhouse.

## Numerical scope

Ideal gas, HEOS pure fluids, IF97 water, quasi-static paths, steady components, Otto/Brayton/Rankine/refrigeration cycles, series conduction, lumped heat capacity, conservative 1D slab and constant-C heat exchangers. Input SI units; heat into system positive, work out positive. Endpoint connectors are schematic. Model limitations and failures must remain visible.

## Development and evidence

`python -m pip install '.[studio,test]'` then `python -m pytest`. The [master handoff](docs/Master-Implementation-Handoff.md) preserves A–L and all scientific contracts. [Evidence ledger](docs/evidence-ledger.json) starts open; passing individual tests does not establish full release qualification.

No safety-critical equipment certification or industrial design claims. Project license pending owner choice; dependency notices are separate.

## Offline installation and qualification

On a connected machine with the same OS, CPU architecture and Python minor version, run
`python tools/wheelhouse.py wheelhouse --extras studio`. Transfer the complete wheelhouse
including the generated hash lock and manifest. Set `AETHER_WHEELHOUSE` to its absolute path
before running the native installer; pip uses no index and verifies every wheel hash.
The manifest records actual package metadata and wheel hashes; it is not legal clearance.
The installer refuses an unrelated existing .venv. Browser automation is a test-only extra,
not a runtime dependency. Runtime network isolation tests block Python socket connections
and browser requests outside the loopback origin; this is not an OS-level sandbox.
