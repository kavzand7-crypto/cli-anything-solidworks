# SOLIDWORKS.md — cli-anything-solidworks SOP

Project-specific analysis for the SOLIDWORKS harness (CLI-Anything Phase 2).

## Backend

| Aspect | Finding |
|---|---|
| Engine | SOLIDWORKS 2019 SP5 (rev 27.5.0), COM server `SldWorks.Application`, `SLDWORKS.exe` |
| Connection | `win32com.client.GetActiveObject` (attach) else `Dispatch` (start). Late binding: some members return values, not callables → `call()` helper |
| Data model | Native `.SLDPRT/.SLDASM/.SLDDRW` binary docs; templates under `C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2019\templates\` |
| Units in API | metres (SI). CLI speaks millimetres, converts ×0.001 |
| Existing CLI | none (SLDWORKS.exe is the GUI) |

## GUI action → API map (verified live)

| GUI action | API call used | Verified |
|---|---|---|
| File > New | `NewDocument(template,0,0,0)` | ✅ probe 1/3 |
| Open | `OpenDoc6(path,type,opts,"",err,warn)` | ✅ probe 2 |
| Sketch on plane | `SelectByID2(plane,"PLANE",…,None,0)` + `SketchManager.InsertSketch` | ✅ |
| Line / rectangle | `CreateLine` ×4 | ✅ |
| Circle | `CreateCircleByRadius` | ✅ probe 3 |
| Centreline axis | `CreateCenterLine` | ✅ probe 6 |
| Boss-Extrude | `FeatureExtrusion2(23 args)` (signature from interop DLL) | ✅ probe 1 |
| Cut-Extrude | `FeatureCut3(26 args)` variant B (T1=1 through-all, Dir=True) | ✅ probe 5 |
| Revolve | `FeatureRevolve(8 args)` with centreline selected | ✅ probe 6 |
| Fillet | `SelectByID2("","EDGE",x,y,z,append)` + `FeatureFillet3(14 args)` | ⚠️ selection ✅, fillet returned None |
| Chamfer | `FeatureChamfer(W,angle,flip)` | signature only |
| Linear pattern | `FeatureLinearPattern(8 args)` | signature only |
| Circular pattern | `FeatureCircularPattern(4 args)` | signature only |
| Mass/Volume | `GetMassProperties()` → volume idx 3 (m³), area idx 4 | ✅ analytic match |
| Bounding box | `GetBodies2(0,True)[0].GetBodyBox()` (m) | ✅ (20×10×15 mm) |
| Save / export | `SaveAs3(path,0,1)` (0 = success) | ✅ SLDPRT + STEP files |
| Screenshot | `ShowNamedView2("Isometric",-1)` + `SaveBMP` | ✅ BM file 1.44 MB |
| Undo/redo | `EditUndo2/EditRedo2` | wired, not probed |

## Pitfalls found by probing (do not rediscover)

1. Late-bound COM returns plain values for properties (`RevisionNumber`,
   `GetTitle`, …) → always go through `call()`.
2. `CreateMassProperties` on `IModelDocExtension` is **not** a member in
   2019 → use `ModelDoc2.GetMassProperties()`.
3. `GetSpecificFeature2()` can return `None` → use `GetBodies2` on the model.
4. `FeatureCut3` verified args (probe 7 matrix, 8 trials):
   `Sd=True, Flip=False, Dir=True` fixes both modes — through-all `T1=1`
   and blind `T1=0, D1=depth` both gave exactly 2575.885 mm³. The earlier
   `Flip=True` variant left only the tool column (424.115 mm³).
5. `gen_py`/makepy cannot read the interop DLL here → signatures were read
   from the assembly via PowerShell reflection instead.
6. Never `Visible=False` / `ExitApp()` on an attached instance — it is the
   user's live session.

## Command groups

`project` (new/open/save/close/list/status), `inspect` (features/mass/bbox/bodies),
`sketch` (rectangle/circle/profile), `feature` (box/extrude/cut/revolve/fillet/
chamfer/pattern-*), `export` (file/screenshot), app (`status/undo/redo/rebuild`),
plus the unified REPL skin. State: the live document inside SOLIDWORKS +
a JSON sidecar (`~/.cli-anything-solidworks/session.json`). Output: human text
or `--json`.
