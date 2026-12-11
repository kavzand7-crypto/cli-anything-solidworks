# cli-anything-solidworks

Operate **SOLIDWORKS 2019** from the command line or an interactive REPL,
through the real SOLIDWORKS COM API (`SldWorks.Application`) — the
HKUDS **CLI-Anything** harness methodology applied to SOLIDWORKS.

This is **not** a reimplementation of SOLIDWORKS. Every command drives
the real application; exports are written by SOLIDWORKS itself.

## Requirements

- Windows + a licensed SOLIDWORKS installation (verified: SOLIDWORKS 2019 SP5)
- Python 3.9+ (verified: 3.14) with `click`, `prompt-toolkit`, `pywin32`

## Install

```powershell
cd solidworks\agent-harness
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

### Command groups

| Group | Commands |
|---|---|
| `project` | `new --kind part\|assembly\|drawing`, `open PATH`, `save [--as PATH]`, `close`, `list`, `status` |
| `inspect` | `features`, `mass` (volume/area/COM), `bbox`, `bodies` |
| `sketch` | `rectangle`, `circle`, `profile --points "x,y;..." [--axis]` |
| `feature` | `box` (one-shot), `extrude --sketch --depth`, `cut --sketch [--depth]` (default through-all), `revolve --sketch [--degrees]`, `fillet --point x,y,z --radius`, `chamfer`, `pattern-linear`, `pattern-circular` |
| `export` | `file PATH` (STEP/STL/SLDPRT/PDF/DXF… by extension), `screenshot PATH [--view]` |
| app | `status`, `undo`, `redo`, `rebuild` |

All dimensions are **millimetres**. Sketch planes: `Front Plane`, `Top Plane`,
`Right Plane`.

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

## Safety model

- If SOLIDWORKS is already running, the harness **attaches** to it. It never
  hides the application, never closes your documents, and never exits it.
- Only documents created by the current session are closed by `project close`.
- Exports refuse to overwrite unless `--overwrite` is given.
- Every command supports `--json`; failures print `{"error": "..."}` in JSON mode.

## Verified behavior (live probes, SOLIDWORKS 2019)

- Create part from `Part.prtdot`, rectangle/circle sketch, boss-extrude,
  cut-extrude (through-all AND blind, probe 7), 360° revolve — volumes
  match analytic values exactly.
- `GetMassProperties` volume, `GetBodies2` bounding box, `SaveAs3` SLDPRT/STEP,
  `SaveBMP` screenshot — all verified against real files.

## Known limits (fail loudly, never fake)

- **Fillet**: edge selection by point works, but `FeatureFillet3` returned
  `None` in probes → the `fillet` command exists and reports the refusal.
- **Blind cut**: verified in probe 7 (`Sd=True, Flip=False, Dir=True`, `T1=0`).
- **Patterns**: wired to the verified signatures; direction selection is
  best-effort and errors are reported, not hidden.
- Loft, sweep, shell/thickness, hole wizard, drawings/mates: roadmap.

## Tests

```powershell
cd solidworks\agent-harness
python -m pytest cli_anything\solidworks\tests -v -s --tb=short
```

Unit tests need no SOLIDWORKS. E2E tests drive the real application and
verify analytic volumes and exported file sizes/magic bytes.
