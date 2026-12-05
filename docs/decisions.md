# Initial engineering decisions

- Use strict SI at the kernel boundary and a narrow explicit conversion registry.
- Use CoolProp HEOS and IF97, never silently change EOS or global references.
- Use sparse cell-centered finite volumes and bounded explicit/backward Euler.
- Use a compact module layout with headless kernel and optional browser/render extras.
- Use a loopback-only browser served by FastAPI, mutation nonce and spawned jobs.
- Use schematic dashed cycle connectors where only endpoints are calculated.
- Current version 0.1.0, not qualified. License choice deferred as required by the handoff.
- Native OmO runtime and direct repository shell were unavailable; use ChatGPT-native orchestration and GitHub connector. Independent CI evidence is required.

- Closure campaign: MIT selected for original code under owner authorization; third-party rights unaffected.
- Numerical policy is a run-fingerprint input, not a change to the original experiment. Default preserves model-specific tolerances; an explicit policy overrides residual checks.
- Recovery copies a validated previous checkpoint into a new workspace rather than overwriting damaged data.
- README architecture/banner are original conceptual graphics; gallery must come from actual SDK computations.
