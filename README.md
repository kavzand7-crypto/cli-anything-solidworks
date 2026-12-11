# cli-anything-solidworks

Control **SOLIDWORKS** from the command line, from scripts, or from an AI agent —
through the real SOLIDWORKS COM API (`SldWorks.Application`).

This is **not** a reimplementation of SOLIDWORKS. Every command drives the real
application you already have installed. Files are written by SOLIDWORKS itself.

Built with the [CLI-Anything](https://github.com/HKUDS/CLI-Anything) harness
methodology. Verified live on **SOLIDWORKS 2019 SP5** (rev 27.5.0) with
Python 3.14 / pywin32.

![Lathe sample part built with this harness](examples/lathe_sample_preview.png)

*The turned part above was built from an engineering drawing: 76 mm long,
Ø40 flanges, Ø15 hub, Ø4 bore, 8× Ø3.1 flange holes on PCD 30.
Final volume 20028.765 mm³, bounding box exactly 76 × 40 × 40 mm.*

## What it can do

- Create / open / save parts, assemblies and drawings
- Sketch: rectangle, circle, arbitrary closed profile, centreline axis
- Features: box (one-shot), boss extrude, cut extrude (through-all and blind),
  360° revolve, linear / circular patterns
- Sheet metal: base flange + edge flanges — e.g. a drawer box in one call
  (`sheet_metal_drawer`), with bend allowance checked against analytic volume
- Inspect: feature list, mass properties (volume / area / centre of mass), bounding box
- Export: STEP / SLDPRT / STL / PDF / DXF and BMP screenshots (converted to PNG by PIL)
- Interactive REPL with history, plus `--json` on every command for agents/scripts

Working examples are in [`examples/`](examples/):

| Example | What it shows | Preview |
|---|---|---|
| `make_drawer.py` | Sheet-metal drawer: 300×200 base, 100 mm walls, 150 mm front, t = R = 1.5 mm | ![drawer](examples/drawer_preview.png) |
| lathe sample (see history / issues) | Revolved turned part + 8 flange holes from a drawing | ![lathe sample](examples/lathe_sample_preview.png) |
| drilled block | 50×40×30 block, through hole Ø10, blind hole Ø8 × 12 deep | ![drilled block](examples/real_part_preview.png) |

## Safety model

- If SOLIDWORKS is already running, the harness **attaches** to it. It never
  hides the application, never exits it, and never closes documents it did not create.
- Only documents created by the current session are closed by `project close`.
- Exports refuse to overwrite an existing file unless `--overwrite` is given.
- Features fail loudly: if SOLIDWORKS refuses a cut, revolve or fillet, you get
  an error — never a silent fake success. Volumes are checked against analytic
  values in the tests.

## Requirements

- Windows + a licensed SOLIDWORKS installation
  (developed and verified on SOLIDWORKS 2019 SP5; other versions use the same COM API)
- Python 3.9+ (verified: 3.14) with `click`, `prompt-toolkit`, `pywin32`, `pillow` (screenshots)

## Install

```powershell
git clone https://github.com/<you>/cli-anything-solidworks.git
cd cli-anything-solidworks
pip install -e .
```

Then the command `cli-anything-solidworks` is on your PATH.
Without installing, run: `python -m cli_anything.solidworks`

Optional environment variables:

| Variable | Meaning |
|---|---|
| `SOLIDWORKS_EXE` | Path to `SLDWORKS.exe` |
| `SOLIDWORKS_PART_TEMPLATE` / `_ASSEMBLY_TEMPLATE` / `_DRAWING_TEMPLATE` | Default templates |
| `CLI_ANYTHING_SOLIDWORKS_HOME` | Session state folder |

## Usage

```powershell
# No arguments -> interactive REPL
cli-anything-solidworks

# One-shot commands (--json anywhere for machine-readable output)
cli-anything-solidworks --json status
cli-anything-solidworks --json project new --kind part
cli-anything-solidworks --json feature box --length 20 --width 10 --depth 15 --centered
cli-anything-solidworks --json inspect mass
cli-anything-solidworks --json inspect bbox
cli-anything-solidworks --json export file out.STEP --overwrite
cli-anything-solidworks --json export screenshot view.bmp --overwrite
```

### Example: bracket blank → STEP + screenshot

```powershell
cli-anything-solidworks --json project new --kind part
cli-anything-solidworks feature box --length 80 --width 40 --depth 6 --centered
cli-anything-solidworks sketch circle --plane "Front Plane" --cx 0 --cy 0 --radius 5
cli-anything-solidworks feature cut --sketch Sketch2
cli-anything-solidworks --json inspect mass
cli-anything-solidworks export file bracket.STEP --overwrite
cli-anything-solidworks export screenshot bracket.bmp --overwrite
```

### Command groups

| Group | Commands |
|---|---|
| `project` | `new --kind part\|assembly\|drawing`, `open PATH`, `save [--as PATH]`, `close`, `list`, `status` |
| `inspect` | `features`, `mass` (volume/area/COM), `bbox`, `bodies` |
| `sketch` | `rectangle`, `circle`, `profile --points "x,y;..." [--axis]` |
| `feature` | `box` (one-shot), `extrude --sketch --depth`, `cut --sketch [--depth]` (default through-all), `revolve --sketch [--degrees]`, `fillet --point x,y,z --radius`, `chamfer`, `pattern-linear`, `pattern-circular`, `drawer` |
| `export` | `file PATH` (STEP/STL/SLDPRT/PDF/DXF… by extension), `screenshot PATH [--view]` |
| app | `status`, `undo`, `redo`, `rebuild` |

All dimensions are **millimetres**. Sketch planes: `Front Plane`, `Top Plane`, `Right Plane`.

## Verified behaviour (live probes, SOLIDWORKS 2019 SP5)

- Create part from `Part.prtdot`, rectangle/circle sketch, boss-extrude,
  cut-extrude (through-all **and** blind), 360° revolve — volumes match
  analytic values exactly (e.g. box 3000.000 mm³; through-hole 2575.885 mm³;
  revolved annulus 6283.19 mm³).
- `GetMassProperties` volume, `GetBodies2` bounding box, `SaveAs3` SLDPRT/STEP,
  `SaveBMP` screenshot — verified against real files (`BM` magic bytes, sizes).
- Sheet-metal drawer: volume 265661.78 mm³ vs analytic 265551.44 mm³
  (+110.34 mm³); outer size exactly 306 × 151.5 × 206 mm.
- Turned lathe sample from drawing: body 20274.078 mm³ vs analytic 20272.377 mm³;
  after 8 flange holes 20028.765 mm³; bbox exactly 76 × 40 × 40 mm; 1 solid body.

## Known limits (fail loudly, never fake)

- **Fillet**: edge selection by point works, but `FeatureFillet3` returned
  `None` in probes → the `fillet` command exists and reports the refusal.
- **Patterns**: wired to the verified signatures; direction selection is
  best-effort and errors are reported, not hidden.
- Loft, sweep, shell/thickness, hole wizard, drawings/mates: roadmap.
- Not tested on other SOLIDWORKS versions or non-English locales.

## Tests

```powershell
python -m pytest cli_anything\solidworks\tests -v -s --tb=short
```

Unit tests need no SOLIDWORKS (8 tests). E2E tests drive the real application
and verify analytic volumes and exported files (5 tests). See
[`cli_anything/solidworks/tests/TEST.md`](cli_anything/solidworks/tests/TEST.md).

## Project layout

```
cli_anything/solidworks/
  solidworks_cli.py        Click CLI + REPL
  utils/sw_backend.py      COM backend (features, sheet metal, export)
  utils/repl_skin.py       REPL appearance (from HKUDS/CLI-Anything)
  core/                    project / export / session helpers
  skills/SKILL.md          agent-facing usage guide
  tests/                   unit + live E2E tests
docs/SOLIDWORKS.md         GUI action -> API mapping and probe notes
examples/                  runnable examples + preview images
```

## Credits & license

Harness methodology and REPL skin: [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything).
SOLIDWORKS® is a trademark of Dassault Systèmes. This project is not affiliated
with Dassault Systèmes or HKUDS.

Code in this repository is released under the MIT License (see `LICENSE`).
You still need your own licensed SOLIDWORKS installation to run it.
