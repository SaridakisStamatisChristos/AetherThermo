# AetherThermo — engineering instructions

## Mission and authority
Build a local-first, offline, CPU-capable thermodynamic and heat-transfer workstation for scientific and educational use. The Master Implementation Handoff is the controlling scientific contract, subject to current user instructions. Never modify neighboring repositories. Inspect target HEAD, worktree, existing instructions, license and CI before changing code. Do not merge, publish, tag, change permissions or delete user work without explicit authority. Keep current and historical frameworks unchanged.

## Workflow
Use core-code-first: typed quantities/state schema, property adapters, independently checked balances, thermal/cycle algorithms, SDK and CLI before UI. A–F contain the initial release; G–L are advanced expansions with separate extras. Execute subcampaigns in dependency order, preserving earlier evidence. Do not expose placeholders, empty functionality, unsupported backend choices, generated benchmark claims or decorative mockups as completed features. A file existing is not acceptance. Use scoped verification per work package, full integrated matrix at final qualification and necessary platform checks. Record actual commands, revisions, outcomes and artifacts. Do not restart completed campaigns without an invalidating change. Preserve negative results and smallest failing inputs. Separate repair and verification passes; do not waive a failed invariant. Stop repeated unchanged failures and report blockers.

## Non-negotiable scientific contracts
- Canonical internal SI; distinguish absolute temperature/difference, absolute/gauge pressure, mass/molar basis, extensive/specific quantities and flow rates. Reject nonfinite or invalid domain inputs; no silent coercion.
- Every fluid state includes backend, version, model, input pair, phase, quality validity and reference identity. Never silently force phase or change EOS/reference. Saturation endpoints and two-phase mixtures obey stated applicability and lever rules. Isolate provider state per worker; no process-global reference changes.
- Closed energy: delta U=Q-W (heat in, work out). Open balance includes declared mass, enthalpy, heat, work and any kinetic/potential terms. Entropy generation checks apply only with defined boundaries. Independent residual evaluation must not rely on solver success. Never clip away a conservation violation or pretend an invalid cycle is valid.
- Enforce actual finite-volume boundary conductance stability limits, conservative fluxes, positive physical parameters and explicit error budgets. Show mesh/time resolution, convergence and failed cases. No automatic unstable timestep clamp without recorded user-selected policy.
- Model ideal assumptions honestly. Distinguish derived, synthetic, published, measured and simulated evidence. Provider self-comparison is not independent physical validation. Never claim applicability to equipment safety, certification, real plant operations or unqualified regimes.

## Architecture and data
Pure scientific modules must not import UI or optional extras. Reuse CoolProp, NumPy/SciPy and mature packages; implement only transparent domain-specific models. Optional TESPy/Cantera and acceleration are capability-gated. SDK/CLI/browser share canonical validators, model execution and result schema. Frozen input/revision/hash per run; preserve masks, diagnostics, units, source and residuals. Export via atomic writes, no unsafe paths or pickle, schema migrations with recovery. No arbitrary code or remote downloads through project input. Loopback-only studio; validate origin/host/nonce, bounded bodies and jobs. Idempotent cancellation and compare-and-swap updates. Keep core independent of GUI, FFmpeg and optional extras. No runtime network, CDN, mandatory GPU, Blender or paid API.

## Scientific visualization
Render only real frozen results. Correct scales, labels, units, legends, phase boundaries and invalid gaps. Animation time is simulated time or explicitly labeled presentation time; never invent intermediate physical states. Static and MP4 artifacts carry scene/run hashes, frame maps and provenance. Gallery examples must be editable and executable. Review actual generated screenshots, figures and videos; no screenshot or mockup substitutes for a working UI.

## Tests and operational gates
Implement analytic fixture tests through production APIs, independent published real-fluid references, property-based and adversarial tests, regression tests, CLI/SDK parity, browser workflows, wheel-installed package tests, offline operation, Windows/Ubuntu native installers and FFmpeg verification. Pin actual dependency versions and licenses; include notices and hashes. Benchmark equivalent semantics and precision; retain all raw samples, hardware and uncertainty. No fabricated numbers or readiness claims. Distinguish optional unavailable capability from failed mandatory capability. Never change tests to hide defects. No green claim without observed CI at exact candidate revision.

## Evidence and handoff
Maintain requirement/campaign ledger with revision, prerequisites, command, result, artifact hash, environment, exclusions and independent reviewer status. VERIFIED means directly observed evidence, not prose. Use PARTIAL/UNVERIFIED/FAILED/N/A with justification. Native integration with other Aether engines requires inspection and actual compatibility test; portable interchange can qualify separately. For continuation report exact current SHA, completed/open gates, rejected experiments, blockers, next action. Preserve all A–F guarantees during G–L. No unsupported SOTA, commercial or production readiness statements.

## Retained implementation-specific instructions

# AetherThermo development

Read docs/Master-Implementation-Handoff.md in full. A–F first, G–L preserved. Keep all physics in the headless SDK. No silent EOS fallback, phase guessing, clipping, fabricated plot data or automatic relaxation of tests. SI absolute units. Preserve input and result identities. Scoped CI during development; complete Windows and Ubuntu 3.11/3.12 matrix only for final qualification. Record exact candidate evidence and open requirements. Do not edit neighboring repos or release/merge without authorization and evidence.

Original code is MIT. Keep actual computed gallery reproducible via tools/gallery.py; never replace it with fabricated scientific output.
