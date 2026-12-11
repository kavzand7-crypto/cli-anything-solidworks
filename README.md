# CLI Anything SOLIDWORKS

<p align="center">
  <strong>Control SOLIDWORKS from the command line, scripts, and AI agents.</strong><br/>
  Real SOLIDWORKS automation through the COM API — not a reimplementation.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Platform-Windows-lightgrey" alt="Platform: Windows">
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/SOLIDWORKS-2019_SP5-ED1C24" alt="SOLIDWORKS 2019 SP5">
  <img src="https://img.shields.io/badge/API-COM%20(SldWorks.Application)-important" alt="COM API">
</p>

---

Drive a real, licensed **SOLIDWORKS** installation from the terminal.
Create parts, sketch profiles, extrude and cut features, revolve turned
profiles, build sheet-metal parts, inspect mass properties, and export
STEP / STL / SLDPRT files — all from one CLI with a REPL and `--json`
output for scripts and AI agents.

Built with the [CLI-Anything](https://github.com/HKUDS/CLI-Anything)
harness methodology — the upstream project that makes software
agent-native through a CLI ([HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything)
· [clianything.cc](https://clianything.cc)). This repository is the
SOLIDWORKS member of that family. Every feature below was verified live against
SOLIDWORKS 2019 SP5 (rev 27.5.0) with Python 3.14 / pywin32, with
volumes checked against analytic values.

> **Important:** This project does **not** replace SOLIDWORKS.
> It automates the SOLIDWORKS you already have installed.
> All `.SLDPRT`, `.STEP`, `.STL` files are written by SOLIDWORKS itself.

> **Where it runs — 100% locally, no server.**
> This tool runs **entirely on your own machine**. There is no cloud
> backend, no processing server, and nothing is sent anywhere.
> The Python CLI talks to **your** SOLIDWORKS through the local COM API
> (`SldWorks.Application`), and all CAD work happens inside your
> installed SOLIDWORKS. If SOLIDWORKS is already open it attaches to
> that window; if not, it starts it on the same PC. The only network
> use is `pip install` (downloading this package) and opening
> documentation. To run it, the user needs Windows + a licensed
> SOLIDWORKS + Python on **that** machine — nothing else.

![Lathe sample part built with this harness](examples/lathe_sample_preview.png)

*Turned part built from an engineering drawing through this CLI:
76 mm long, Ø40 flanges, Ø15 hub, Ø4 bore, 8× Ø3.1 flange holes on PCD 30.
Final volume 20028.765 mm³, bounding box exactly 76 × 40 × 40 mm, one solid body.*

### From drawing to part — the lathe sample in full

The source engineering drawing, then the part this CLI built from it,
from six standard views (captured with `ShowNamedView2` + `SaveBMP`
right after the build, on the same open document):

<p align="center">
  <img src="examples/lathe_drawing.png" alt="Source engineering drawing (Xometry lathe sample)" width="860"/>
  <br/><em>Source drawing — Xometry lathe sample v2.0, stainless steel, 2:1. Overall 76 mm, Ø40 flanges, Ø15 hub, Ø4 centre bore, 8× Ø3.1 holes on PCD 30.</em>
</p>

| Isometric | Front (side profile) |
|---|---|
| ![Isometric](examples/lathe_iso.png) | ![Front view](examples/lathe_front.png) |
| **Back** | **Left end** |
| ![Back view](examples/lathe_back.png) | ![Left view](examples/lathe_left.png) |
| **Top** | **Right end (flange + holes)** |
| ![Top view](examples/lathe_top.png) | ![Right view](examples/lathe_right.png) |

All six views are views of the one solid: 76 × 40 × 40 mm,
volume 20028.765 mm³ (body 20274.078 mm³ before the 8 flange holes,
analytic 20272.377 mm³).

## Table of Contents

- [Features](#features)
- [Examples](#examples)
- [Requirements](#requirements)
- [How and where it runs](#how-and-where-it-runs)
- [Languages](#languages)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Usage](#usage)
- [Command Reference](#command-reference)
- [Safety Model](#safety-model)
- [Verified Behaviour](#verified-behaviour)
- [Known Limits](#known-limits)
- [Roadmap](#roadmap)
- [Tests](#tests)
- [Project Layout](#project-layout)
- [Contributing](#contributing)
- [License & Credits](#license--credits)

## Features

| Area | What you can do |
|---|---|
| **Projects** | Create / open / save parts, assemblies and drawings |
| **Sketching** | Rectangle, circle, arbitrary closed profile, centre-line axis on Front / Top / Right planes |
| **Features** | One-shot box, boss extrude, cut extrude (through-all & blind), 360° revolve, linear & circular patterns |
| **Sheet metal** | Base flange + edge flanges — a full drawer box in one call (`feature drawer`) |
| **Inspection** | Feature list, mass properties (volume / area / centre of mass), bounding box, bodies |
| **Export** | STEP, SLDPRT, STL, PDF, DXF, plus BMP screenshots (convertible to PNG) |
| **Automation** | Interactive REPL with history, `--json` on every command, Python API for scripts |

- ✅ Works with a SOLIDWORKS instance that is already open — it attaches, never hides or exits it
- ✅ Fails loudly — if SOLIDWORKS refuses an operation you get an error, never a fake success
- ✅ Volume-checked in tests against analytic values, not just "no error returned"
- ✅ All dimensions in **millimetres** at the CLI boundary

## Examples

| Example | Shows | Preview |
|---|---|---|
| `examples/make_drawer.py` | Sheet-metal drawer — 300×200 base, 100 mm walls, 150 mm front, thickness = bend radius = 1.5 mm | ![drawer](examples/drawer_preview.png) |
| Turned lathe part (from drawing) | Revolved profile + 8 flange holes cut on the Right Plane | ![lathe sample](examples/lathe_sample_preview.png) |
| Drilled block | 50×40×30 block, through hole Ø10, blind hole Ø8 × 12 mm deep | ![drilled block](examples/real_part_preview.png) |

## Requirements

- Windows 10/11
- A licensed SOLIDWORKS installation
  (developed & verified on **SOLIDWORKS 2019 SP5**; other versions expose the same COM API)
- Python 3.9+ (verified: 3.14) with: `click`, `prompt-toolkit`, `pywin32`, `pillow` (screenshots)

## How and where it runs

**On the user's own PC. Always. Nothing runs anywhere else.**

```
You ──> cli-anything-solidworks (Python, on your PC)
             │   local COM call (Windows, same machine)
             ▼
        Your SOLIDWORKS ──> builds the part, writes SLDPRT / STEP / STL
```

- No server, no account, no internet connection needed after install.
- Your files stay on your disk. Nothing is uploaded.
- Works offline next to an already-open SOLIDWORKS window.
- The only requirement on that machine: a licensed SOLIDWORKS
  installation and Python 3.9+ (see [Requirements](#requirements)).

## Languages

Measured by lines of tracked source in this repository
(~3,170 lines of text; the PNG previews are images, not code):

| Language | Share | Lines | Used for |
|---|---:|---:|---|
| 🐍 Python | **78.3%** | ~2,485 | CLI, COM backend, tests, examples |
| 📝 Markdown | **20.4%** | ~650 | README, docs, skill guide |
| 📄 Other (LICENSE text etc.) | 1.3% | ~40 | License |

GitHub shows the same split in the repo sidebar
(**Python 78.3% · Markdown 20.4% · Other 1.3%**).

## Installation

```powershell
git clone https://github.com/kavzand7-crypto/cli-anything-solidworks.git
cd cli-anything-solidworks
pip install -e .
```

Then the `cli-anything-solidworks` command is on your PATH.

Without installing, run it as a module:

```powershell
python -m cli_anything.solidworks
```

### Optional environment variables

| Variable | Meaning |
|---|---|
| `SOLIDWORKS_EXE` | Path to `SLDWORKS.exe` |
| `SOLIDWORKS_PART_TEMPLATE` | Default part template (`.prtdot`) |
| `SOLIDWORKS_ASSEMBLY_TEMPLATE` | Default assembly template (`.asmdot`) |
| `SOLIDWORKS_DRAWING_TEMPLATE` | Default drawing template (`.drwdot`) |
| `CLI_ANYTHING_SOLIDWORKS_HOME` | Session state folder |

## Quick Start

```powershell
# 1) Check the connection (starts SOLIDWORKS if it is not running)
cli-anything-solidworks --json status

# 2) Create a part and a box
cli-anything-solidworks --json project new --kind part
cli-anything-solidworks --json feature box --length 20 --width 10 --depth 15 --centered

# 3) Check the result — volume must be 3000 mm³
cli-anything-solidworks --json inspect mass

# 4) Export
cli-anything-solidworks --json export file out.STEP --overwrite
cli-anything-solidworks --json export screenshot view.bmp --overwrite
```

## Usage

Run with no arguments for the interactive REPL:

```powershell
cli-anything-solidworks
```

One-shot commands — add `--json` anywhere for machine-readable output
(for agents and scripts):

```powershell
cli-anything-solidworks --json status
cli-anything-solidworks --json project new --kind part
cli-anything-solidworks feature box --length 80 --width 40 --depth 6 --centered
cli-anything-solidworks --json inspect mass
cli-anything-solidworks --json inspect bbox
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

### Python API

```python
from cli_anything.solidworks.utils.sw_backend import SWBackend

sw = SWBackend()
sw.connect()
doc, created = sw.new_document("part")
sw.box(50, 40, 30, centered=True)
sw.cut_circle("Front Plane", -15, 0, 5)          # through hole Ø10
print(sw.mass_properties())                      # {'volume_mm3': ..., ...}
sw.save_as("real_part.SLDPRT", overwrite=True)
sw.close_document(doc, created_only=True)
```

## Command Reference

| Group | Commands |
|---|---|
| `project` | `new --kind part\|assembly\|drawing` · `open PATH` · `save [--as PATH]` · `close` · `list` · `status` |
| `inspect` | `features` · `mass` (volume / area / centre of mass) · `bbox` · `bodies` |
| `sketch` | `rectangle` · `circle` · `profile --points "x,y;..." [--axis]` |
| `feature` | `box` (one-shot) · `extrude --sketch --depth` · `cut --sketch [--depth]` (default: through-all) · `revolve --sketch [--degrees]` · `fillet --point x,y,z --radius` · `chamfer` · `pattern-linear` · `pattern-circular` · `drawer` |
| `export` | `file PATH` (format by extension: STEP / STL / SLDPRT / PDF / DXF…) · `screenshot PATH [--view]` |
| app | `status` · `undo` · `redo` · `rebuild` |

Sketch planes: `Front Plane`, `Top Plane`, `Right Plane`.

## Safety Model

This harness is designed to be safe to run next to your own work:

- If SOLIDWORKS is already running, the harness **attaches** to it.
  It never hides the application, never exits it, and never closes
  documents it did not create.
- Only documents created by the current session are closed by `project close`.
- Exports refuse to overwrite an existing file unless `--overwrite` is given.
- Features fail loudly: if SOLIDWORKS refuses a cut, revolve or fillet,
  you get an error — never a silent fake success.
- Every command supports `--json`; in JSON mode failures print `{"error": "..."}`.

## Verified Behaviour

Live probes on SOLIDWORKS 2019 SP5 (volumes vs analytic values):

- Box 20×10×15 → **3000.000 mm³** exactly.
- Through hole Ø6 in that box → **2575.885 mm³**.
- 360° revolved annulus → **6283.19 mm³**.
- Drilled block 50×40×30 (Ø10 through + Ø8×12 blind) → **57040.620 mm³** exactly,
  re-opened from the saved `.SLDPRT` and re-measured.
- Sheet-metal drawer → 265661.78 mm³ vs analytic 265551.44 mm³ (+110.34 mm³,
  bend-region discretisation); outer size exactly 306 × 151.5 × 206 mm.
- Turned lathe sample → body 20274.078 mm³ vs analytic 20272.377 mm³;
  after 8 flange holes 20028.765 mm³; bbox exactly 76 × 40 × 40 mm; 1 solid body.
- `SaveAs3` SLDPRT/STEP and `SaveBMP` screenshots verified against real files
  (sizes and `BM` magic bytes).

## Known Limits

Honest limits — these fail with an error instead of pretending to work:

- **Fillet:** edge selection by point works, but `FeatureFillet3` returned
  `None` in probes → the `fillet` command exists and reports the refusal.
- **Patterns:** wired to the verified signatures; direction selection is
  best-effort and errors are reported, not hidden.
- Loft, sweep, shell/thickness, hole wizard, drawing views and mates: not yet implemented.
- Not tested on other SOLIDWORKS versions or non-English locales.

## Roadmap

- [ ] Fillet via alternative edge-selection API
- [ ] Shell / thickness, loft, sweep
- [ ] Hole wizard features
- [ ] Drawing creation and views
- [ ] Assembly mates
- [ ] CI with a mock COM backend (unit tests already run without SOLIDWORKS)

## Tests

```powershell
python -m pytest cli_anything\solidworks\tests -v -s --tb=short
```

- **Unit tests** (`test_core.py`, 8 tests) — no SOLIDWORKS needed.
- **E2E tests** (`test_full_e2e.py`, 5 tests) — drive the real application and
  verify analytic volumes and exported files.

See [`cli_anything/solidworks/tests/TEST.md`](cli_anything/solidworks/tests/TEST.md).

## Project Layout

```
cli_anything/solidworks/
  solidworks_cli.py        Click CLI + interactive REPL
  utils/sw_backend.py      COM backend: features, sheet metal, export
  utils/repl_skin.py       REPL appearance (from HKUDS/CLI-Anything)
  core/                    project / export / session helpers
  skills/SKILL.md          Agent-facing usage guide
  tests/                   unit + live E2E tests
docs/SOLIDWORKS.md         GUI action → API mapping and probe notes
examples/                  Runnable examples + preview images
```

## Author & Contributors

| | Name | Role |
|---|---|---|
| 👤 | **[Arian](https://github.com/kavzand7-crypto)** (`kavzand7-crypto`) | **Project author & maintainer** — idea, requirements, live verification on SOLIDWORKS 2019 |
| 🤖 | Codebuff / Freebuff | Coding assistant that built the harness under Arian's direction |

Upstream methodology: [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything).

## Contributing

Issues and pull requests are welcome. Please:

1. Keep the "fail loudly" rule — never fake a result SOLIDWORKS refused.
2. Verify volume changes against analytic values before claiming a feature works.
3. Run the unit tests (`python -m pytest cli_anything/solidworks/tests/test_core.py -v`).

## License & Credits

Harness methodology and REPL skin: the upstream
[HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) project
([clianything.cc](https://clianything.cc)). This repository is an
independent SOLIDWORKS implementation in that family — see the upstream
repo for the full CLI-Anything ecosystem and other software harnesses.

SOLIDWORKS® is a trademark of Dassault Systèmes. This project is not
affiliated with Dassault Systèmes or HKUDS. You still need your own
licensed SOLIDWORKS installation to run it.

Code in this repository is released under the [MIT License](LICENSE).
