# Failure and repair ledger

- F-001: Scoped CI at c3ea23bbe8f0bcdb1771a30eb3fc0f622c06d027, [run 47522333586](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47522333586): 61 passed, 2 failed, both Rankine IF97 pump flash. Earliest invalidated phase: property adapter (B3). Backward IF97 correlation returns input enthalpy but forward internal energy/density at approximate temperature, so h-u-pv fails. Repair: bracketed forward EOS inversion with explicit saturation lever-rule pair; preserve tolerance and record original/resolved pair. Add direct regression and forward pair comparison. Reverification pending until observed.

- F-002: At 055b666dcf10829efd63af615ce98e4f4b37d8ad, [run 47522508975](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47522508975) 61 passed, 3 failed. IF97's saturation ambiguity uses relative pressure margin (3.3e-3 percent), not relative temperature. Repair searches a valid endpoint on the correct side with bounded expansion; no state perturbation, no tolerance relaxation. Re-run the regression and dependent cycles.

- Scoped runs 47523391418 and 47523518820: new topology test rejected Brayton closure because identical thermodynamic values had distinct input-pair provenance. Preserve exact identity metadata and compare the physical state variables with explicit strict numeric tolerance instead. No original scientific test changed.

- Scoped run 47523698251: 94 numerical/contract/offline tests passed, one actual API run failed. A signaled process sentinel was treated as a completed process before reaping; the worker was wrongly reported as timed out. Join signaled child under the manager lock before checking exit code. Retest original API test unchanged.

## Consolidated closure repairs
- Scoped run 47544361006: 156 pass, two failures from temporarily inconsistent media keyword across storage/exchange batch. Reconciled in cc634b0; existing tests preserved.
- Scoped run 47544494855: numeric tests passed; portrait export reached actual PNG output, media filename validation failed because a raw regex had two backslashes before the extension. Corrected literal regex, retained test.

- Scoped run 47545358342: 164 passed, one failed because original display quantity metadata was still restricted to string-only display values. Extend all three embedded/public schemas to allow the exact typed quantity provenance object; retain the regression and all earlier acceptance checks.

- Integrated run 47545659145, Ubuntu 3.11: 175 tests passed, browser comparison assertion failed on a vertical T–s isentropic segment with a zero-width SVG bounding box. The curve was present with real data and purple stroke. Use P–v for visible nondegenerate overlay and assert all four paths plus actual sampled point count; retain comparison, undo/redo, narrow, invalid-gallery and all-18 browser requirements.

- Integrated run 47545659145: four browser failures from applying a nonzero-area visibility assertion to a physically vertical T–s isentrope; Windows additionally exposed clock-resolution dependence in sweep deadline. Prior repair selected P–v for geometric assertion and pinned Ubuntu 24.04 for scoped browser. Scoped 47546304844 exposed an actual UI race: invalid fixture fetched asynchronously, Run could save the preceding draft, and test could observe previous result. Cache fixtures before enabling Load; synchronous selection; acquire run lock before first await; assert exact input and new run history. Sweep expiry includes equality and post-loop check; deterministic clock regression.
