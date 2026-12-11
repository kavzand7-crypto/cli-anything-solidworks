# TEST.md — cli-anything-solidworks

Test plan written before implementation (HARNESS.md Phase 4), results appended after (Phase 6).

## Test inventory plan

- `test_core.py`: ~8 unit tests (no SOLIDWORKS needed)
- `test_full_e2e.py`: ~8 E2E tests (real SOLIDWORKS backend, subprocess CLI)

## Unit test plan (`test_core.py`)

- `utils/sw_backend.py`: `find_template` resolves Part/Assembly/Drawing templates on
  this machine; `call()` handles both method and value members; mm conversion constants.
- `core/session.py`: set/get active document round-trips through the JSON sidecar.
- `core/export.py`: export rejects unsupported extensions; accepts .STEP/.SLDPRT.

## E2E test plan (`test_full_e2e.py`)

Must invoke the real SOLIDWORKS 2019 backend and verify the written files
(magic bytes / size / analytic volume), per HARNESS "true backend" rule.

- **Box workflow**: `project new` (part) → `feature box 20x10x15` → `inspect mass`
  (volume == 3000 mm³) → `inspect bbox` (20×10×15) → `export file` SLDPRT + STEP
  (files exist, size > 0) → `export screenshot` BMP (BM magic).
- **Cut workflow**: box + circle sketch + `feature cut --through-all` →
  volume == box − π·r²·depth (validated in probes: 3000 − 424.115 = 2575.885 mm³).
- **Revolve workflow**: axis profile sketch + `feature revolve 360` →
  volume == π·(R²−r²)·h (validated in probe 6).
- **CLI subprocess**: `_resolve_cli("cli-anything-solidworks")` runs `--help`,
  `--json project new`, full box workflow from another cwd.

## Realistic workflow scenarios

1. **Bracket blank**: new part → box 80×40×6 → circle cut → export STEP + screenshot.
2. **Annular shaft**: new part → profile with axis → revolve 360 → inspect mass.
3. **Saved round-trip**: create box, save SLDPRT, close, reopen, inspect features.

## Coverage notes / known limits (from live probes)

- **Fillet**: edge selection by point works; `FeatureFillet3` returned `None`
  in probes with both plain and array radii → CLI command exists but fails
  loudly with an actionable message. NOT counted as working.
- **Blind cut**: verified in probe 7 (`Sd=True, Flip=False, Dir=True`,
  `T1=0, D1=depth`) — CLI test above (`Cut-Extrude2`) removed π·2²·5 mm³
  exactly for a full-depth blind hole; a half-circle on the box edge
  removed exactly half (probe 8, π·2²·2.5).
- **Patterns**: signatures verified against the interop DLL; selection of
  direction edge/axis is best-effort. Fail loudly if refused.
- **Loft/sweep/shell/thickness/hole-wizard**: not exposed (no verified
  signatures in this environment). Listed in README as roadmap.

## Test results

Appended after running: `pytest -v -s --tb=short`

### 2026-12-10 (SOLIDWORKS 2019 SP5, Python 3.14.6)

- Unit (`test_core.py`): **8 passed** in 0.15 s.
- E2E (`test_full_e2e.py`): **5 passed** in 17.6 s against the live
  `SldWorks.Application` COM backend (attached to the running instance;
  the user's open documents were never closed or hidden). Verified values:
  - Box 20×10×15 mm: volume 3000.000 mm³, bbox 20×10×15 mm.
  - Through-all circle cut r=3: 2575.885 mm³ (expected 2575.885).
  - Blind circle cut r=2, depth 5 (CLI, probe 8): −π·2²·5 exactly.
  - Revolve 360° annulus: 6283.19 mm³ (expected 6283.19).
  - Exported files: `e2e_box.SLDPRT` 53,387 B, `e2e_box.STEP` 15,855 B,
    `e2e_box.bmp` 3,240,054 B (BM magic); CLI-subprocess STEP 15,851 B.

All 13 tests pass. Fillet remains the only known refusal (fails loudly).
