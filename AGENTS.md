# AetherThermo development

Read docs/Master-Implementation-Handoff.md in full. A–F first, G–L preserved. Keep all physics in the headless SDK. No silent EOS fallback, phase guessing, clipping, fabricated plot data or automatic relaxation of tests. SI absolute units. Preserve input and result identities. Scoped CI during development; complete Windows and Ubuntu 3.11/3.12 matrix only for final qualification. Record exact candidate evidence and open requirements. Do not edit neighboring repos or release/merge without authorization and evidence.

Original code is MIT. Keep actual computed gallery reproducible via tools/gallery.py; never replace it with fabricated scientific output.
