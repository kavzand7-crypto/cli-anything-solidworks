---
name: "cli-anything-solidworks"
description: "Operate SOLIDWORKS 2019 from the command line via COM API: create parts/assemblies/drawings, sketch, extrude/cut/revolve, inspect mass/bbox, export STEP/STL/PDF and screenshots. Use --json for machine-readable output."
---

# cli-anything-solidworks

Drive the real SOLIDWORKS application through its COM API. Every command
attaches to a running instance when present and never hides/closes it.

## Install

```powershell
cd solidworks\agent-harness
pip install -e .
```

Command: `cli-anything-solidworks` (or `python -m cli_anything.solidworks`).
No arguments → interactive REPL.

## Rules for agents

- Always pass `--json` (as the first flag) for machine-readable output.
- Dimensions are **millimetres**. Planes: `Front Plane`, `Top Plane`, `Right Plane`.
- Inspect before you modify: `inspect features`, `inspect mass`, `inspect bbox`.
- `project new` remembers the active document; later commands use it by default,
  or pass `--doc TITLE`. Get the title from `--json` output of `project new`.
- Never guess sketch names: read them from `inspect features` (type `ProfileFeature`).
- Exports refuse to overwrite without `--overwrite`.
- Exit code ≠ 0 or `{"error": ...}` means the operation did not happen. Do not
  treat a printed message as success; verify with `inspect mass` / file checks.

## Commands

```text
status                                   exe, templates, open docs
project new --kind part|assembly|drawing [--template PATH]
project open PATH [--read-only]
project save [--doc T] [--as PATH]
project close [--doc T]
project list
inspect features|mass|bbox|bodies [--doc T]
sketch rectangle --width W --height H [--plane P] [--x X --y Y | --centered]
sketch circle --radius R [--plane P] [--cx X --cy Y]
sketch profile --points "x,y;x,y;..." [--axis]
feature box --length L --width W --depth D [--centered]
feature extrude --sketch NAME --depth D [--reverse]
feature cut --sketch NAME [--depth D]        (default: through-all)
feature revolve --sketch NAME [--degrees 360]
feature fillet --point x,y,z ... --radius R
feature chamfer --point x,y,z ... --distance D [--angle 45]
feature pattern-linear --feature NAME --count N --spacing S [--direction NAME]
feature pattern-circular --feature NAME --count N [--angle 360] [--axis NAME]
export file OUT [--overwrite]
export screenshot OUT.bmp [--view Isometric] [--overwrite]
undo | redo | rebuild
```

## Examples

```powershell
cli-anything-solidworks --json project new --kind part
cli-anything-solidworks --json feature box --length 20 --width 10 --depth 15 --centered
# {"feature": "Boss-Extrude1", "volume_mm3": 3000.0, ...}
cli-anything-solidworks --json inspect mass
cli-anything-solidworks --json export file C:\out\box.STEP --overwrite
```

```powershell
# bracket: box, centre hole (through-all cut), verify volume, export
cli-anything-solidworks --json project new --kind part
cli-anything-solidworks feature box --length 80 --width 40 --depth 6 --centered
cli-anything-solidworks sketch circle --plane "Front Plane" --cx 0 --cy 0 --radius 5
cli-anything-solidworks --json feature cut --sketch Sketch2
cli-anything-solidworks --json inspect mass
cli-anything-solidworks export file bracket.STEP --overwrite
```

## Known limits (verified by live probes)

- Through-all cut works; blind cut may be refused (CLI reports it).
- Fillet: edge selection works, `FeatureFillet3` may return None → command
  fails loudly. Do not claim a fillet succeeded without checking `inspect features`.
- Patterns need a selectable direction/axis; failures are reported.
- Loft/sweep/shell/hole-wizard/drawings/mates: not exposed yet.

## Safety

Attach-only to a running instance; never hides it, never exits it, never closes
documents it did not create. `project close` closes the remembered/active doc.
