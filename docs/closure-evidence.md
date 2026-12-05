# A–F consolidated closure evidence

**Code candidate:** `804f375ed828dfafa35f6750ef74f193afd9dafd`  
**Status:** partial development candidate; not v1.0 qualified.

## Observed execution

* Baseline native qualification at `4b7baa9`: [four lanes, 130 tests per lane](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47524606640).
* Closure candidate: [scoped CI](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47541567060), 143 scientific/contract tests + 3 installed workbench tests = 146 passed. The scoped run deliberately excludes the integrated video and browser suites.
* Exact-candidate integrated matrix: [run 47541674415](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47541674415).
  * qualify (ubuntu-24.04, 3.12): success
  * qualify (ubuntu-24.04, 3.11): success
  * qualify (windows-latest, 3.11): success
  * qualify (windows-latest, 3.12): success
* All four exact-code-candidate lanes completed successfully: 150 tests each (600 test executions), 17 warnings each, plus one separate isolated offline replay per Ubuntu lane.
* Ubuntu 24.04 / Python 3.12 integrated job: 150 passed plus separate isolated offline replay; downloaded and inspected [artifact 15942310176](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47541674415/artifacts/15942310176).
* Candidate Ubuntu 3.12 wheel SHA-256: `e6ec72434c262815dd59bd6895e20cec6f01583bb6b1d55bca35aa53551c1203`.
* Candidate Ubuntu 3.12 dependency manifest SHA-256: `d35d55b574451461972d0d847c6ca1115c67a7845b88dbe19c62a5cb788463b0`. Actual wheel contains `aetherthermo-0.1.0.dist-info/licenses/LICENSE`.

## Measured benchmark evidence (Ubuntu 24.04 / Python 3.12 only)

Measured in the CI x86_64 environment. CPU model was not identified in this artifact. Seven raw samples per gallery workload are retained in benchmark.json, with median and IQR. These are execution observations, not speedup claims or universal performance guarantees.

| Workload | Median ms |
|---|---:|
| Ideal state | 3.563 |
| IF97 state | 3.325 |
| CO2 HEOS state | 4.469 |
| Water saturation dome | 11.903 |
| Otto | 9.210 |
| Brayton | 9.450 |
| Rankine | 4.734 |
| Refrigeration | 20.203 |
| Slab sine | 13.064 |
| Counterflow exchanger | 3.740 |
| PNG 1600 × 900 | 115.424 |

Cold process import: 0.209 s. Process peak RSS: 170628 KiB (Linux getrusage; not per workload). Direct 100 enthalpy-only CoolProp calls median 11.473 ms; full wrapper median 110.100 ms. Outputs agree but the wrapper computes additional properties and diagnostics, so these are **not equivalent total workloads** and imply no speedup.

## Visual review

Actual candidate Otto 1280×720 and baseline Otto/slab captures were retrieved and viewed. The computed curves, editable inspector and run history are present. The 1280 view has small labels in the static plot and additional panels below the fold. Slab heatmap has labeled time/position and temperature legend. Full portrait, video visual review and narrow-screen accessibility remain open. The committed scientific gallery is actual installed-SDK output from scoped run 47541153865. Banner and architecture art are conceptual, not screenshots.

## Qualification limits

See [evidence ledger](evidence-ledger.json) for all 30 requirements, sources and remaining acceptance checks. No external native adapter compatibility, full redistribution/legal clearance, complete UI or v1.0 qualification is asserted. The original A–L master handoff and G–L expansion are retained. No neighboring repository changes, merge or tag.

## Consolidated A–F repair cycle

New implementation: bare-v1 migration with byte-preserved backup; original quantity metadata; typed balances, bounded sweep deadlines and chunks; independent cycle topology/state checks; full publication layouts and media-inclusive bundles; browser overlay, diagnostics, playback, invalid fixtures and ordered schematic; two-grid refinement sensitivity; vector kernels for admitted ideal T,p and exchanger duties; bundled notice inventory, fixed workload benchmarks and explicit wheelhouse installer arguments. The qualification matrix must run on the new candidate; prior green results do not qualify it. The vector duty kernel does not claim spatial-profile equivalence.

## Current repair qualification

The integrated run 47545659145 passed 175/176 tests on both Ubuntu lanes; both Windows lanes passed 174/176. Browser visibility assertion on a vertical physical path and sweep clock quantization were the defects. The follow-up scoped run 47546304844 exposed an invalid-fixture selection/run race. Repaired in 55c675f; regression now asserts the normalized canonical fixture, new run history, and exact instability diagnostic. The original matrix remains failed evidence; a new integrated matrix is required.
