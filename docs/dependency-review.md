# Observed wheel metadata register

Reviewed actual baseline Ubuntu 3.11 manifest (SHA-256 `92566ccdd878d68b991ce9d3cc3fe48232606ed50e07a940c29c8b55549259f1`) and candidate Ubuntu 3.12 manifest (SHA-256 `d35d55b574451461972d0d847c6ca1115c67a7845b88dbe19c62a5cb788463b0`). Exact original manifests and hashes are retained in CI artifacts. This is a package-metadata review, not a complete audit of bundled libraries or legal clearance. The original code now includes MIT in its wheel. Install-time transitive resolution is captured in each generated wheelhouse lock.

| Package(s) | Observed declared license family |
|---|---|
| AetherThermo 0.1.0 (candidate) | MIT, license included |
| annotated-types, anyio, attrs, fastapi, h11, iniconfig, jsonschema, jsonschema-specifications, pydantic, pydantic_core, pyee, pyparsing, pytest, referencing, rpds-py, typing-inspection | MIT |
| click, contourpy, cycler, httpcore, httpx, idna, kiwisolver, numpy, pluggy, python-dateutil, scipy, starlette, uvicorn | BSD family |
| certifi, hypothesis | MPL-2.0 |
| greenlet | MIT AND PSF-2.0 |
| fonttools | MIT metadata; bundled notices retained |
| matplotlib, typing_extensions | PSF family |
| packaging | Apache-2.0 OR BSD-2-Clause |
| pillow | MIT-CMU |
| playwright, sortedcontainers, tzdata | Apache family |
| CoolProp 7.1.0 | Upstream MIT; baseline metadata scanner did not find a matching notice path |

The baseline scanner did not identify matching license paths for NumPy, SciPy or CoolProp, which is not evidence that the wheel lacks notices. Their vendor libraries and bundled data need a complete review before redistribution of the combined wheelhouse. No FFmpeg/Chromium binary is bundled in the project. Test-only packages are not required for normal runtime. See [Third-party notices](../THIRD_PARTY_NOTICES.md).

Evidence: [baseline artifact](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47524606640/artifacts/15934357252), [candidate artifact](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47541674415/artifacts/15942310176).

## Repaired candidate inventory

[Ubuntu 3.12 final artifact](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47547216643/artifacts/15944611791), manifest SHA-256 `6de05c883e3a563fe646a3b6aac6f63ba9f9e587e1e376a350d2ccd91a0ba2be`: 46 distributions, 45 with identified bundled notices. NumPy 2.2.6 has four, SciPy 1.15.3 five. CoolProp 7.1.0 has zero identified wheel notices; upstream [MIT license at v7.1.0](https://github.com/CoolProp/CoolProp/blob/v7.1.0/LICENSE) observed. The exact wheel metadata, license paths/hashes, native filenames and extracted notices are in the artifact. Review all bundled library terms and supply applicable notices before redistribution; not legal clearance.

## Source notice recovery

The pinned CoolProp v7.1.0 source and identified external dependency license texts are preserved under `third-party/coolprop/`, with source revision/path registry. Wheelhouse generation hashes and copies these supplemental texts. Source inclusion is conservative: presence in the source tree does not establish that a component is compiled into a particular platform wheel. Binary-specific redistribution and fluid data rights still require review; missing source notices are recorded rather than guessed.

## Source-only publication decision

Owner approved source-only v1.0.0; combined dependency wheelhouse and external binaries excluded from release assets. [Final Ubuntu 3.12 inventory](https://github.com/SaridakisStamatisChristos/AetherThermo/actions/runs/47551074887/artifacts/15946580504) contains 47 distributions, 10 supplemental notice texts, manifest SHA-256 `d78e14c46ad3d4a8545130936212a6e60d0d47be6e00dc112212a54c0f2de592`, CycloneDX SBOM SHA-256 `5f83d22499bc47ddea7f44b57f070846ee91b70cb1e62d84a3803499dba1ac46`. NIST declaration and missing standalone notice, Eigen source notice gap, and binary/data-specific review retained in registry. No claim that changing original MIT license would remove third-party obligations.
