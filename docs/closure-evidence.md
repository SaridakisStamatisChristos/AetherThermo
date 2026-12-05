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

## Repaired candidate — completed integrated qualification

Code candidate `368ebe72e23019ca5eaf5cc1ee6b8b5447d69069`: [scoped 173 passed](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47546911156); [integrated 4/4 green](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47547216643), 176 passed per lane (704 executions), 17 warnings per lane, plus two isolated Linux replay passes. No required scientific/browser/video test skipped. Platform-specific setup and the extra long video benchmark are intentionally conditional. The previous failure evidence is retained.

Observed Ubuntu 3.12 [artifact 15944611791](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47547216643/artifacts/15944611791): manifest SHA-256 `6de05c883e3a563fe646a3b6aac6f63ba9f9e587e1e376a350d2ccd91a0ba2be`; wheel SHA-256 `ca67107f1b15b75828f25836c901302b4776ab76c1651898c92b324a0f1a7a73`. CPU Intel Xeon 6975P-C, 4 logical cores. Median measured workloads:

| Workload | Median | Target | Result |
|---|---:|---:|---|
| 100,000 ideal T,p batch | 9.963 ms | 2 s | met |
| 1,000 HEOS T,p full states | 3.295 s | 5 s | met |
| Explicit 200 cells / 2000 steps | 20.166 ms | 5 s | met |
| BE 1000 cells / 500 steps | 15.923 ms | 5 s | met |
| 10,000 exchanger duties (no profiles) | 0.433 ms | 2 s | met |
| PNG 1920×1080 | 155.780 ms | 3 s | met |
| MP4 300 frames, 1280×720 | 34.792 s | 180 s | met |

Seven repetitions for cheap workloads, three for video. Not speedup claims; actual benchmark raw samples and IQR retained in artifact. Per-workload memory and equivalent complete provider baseline are still not certified. Visual inspection of actual Otto and slab screenshots confirms charts, editable inspector, history, time slider and residual table; small static plot labels at 1280 and below-fold content remain. No actual portrait/video visual review claimed.

Acceptance ledger: 17 VERIFIED / 13 PARTIAL. The integrated matrix passed; strict handoff closure is not synonymous with passing CI. No release tag or merge.
