"""cli-anything-solidworks — Click CLI + REPL for SOLIDWORKS (via COM API).

Run with no arguments to enter the REPL. Every command supports --json
for machine-readable output (agent consumption).

Safety: commands attach to a running SOLIDWORKS instance when one exists
and NEVER hide it, close the user's documents, or exit the app, unless
the instance was started by this harness itself.
"""
import json
import os
import sys

import click

from cli_anything.solidworks.core import export as export_mod
from cli_anything.solidworks.core import project as project_mod
from cli_anything.solidworks.core import session as session_mod
from cli_anything.solidworks.utils.sw_backend import (
    SolidWorksSession,
    call,
    find_exe,
    find_template,
)

VERSION = "1.0.0"

_backend = SolidWorksSession()


def backend():
    return _backend


def _emit(ctx, data, human_fn):
    if ctx.obj.get("json"):
        click.echo(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    elif human_fn is not None:
        human_fn(data)


def _resolve_doc(title=None):
    return backend().get_document(title or session_mod.get_active())


def _remember(model):
    session_mod.set_active(call(model, "GetTitle"))


# ----------------------------------------------------------------------
@click.group(invoke_without_command=True)
@click.option("--json", "as_json", is_flag=True, help="Machine-readable JSON output.")
@click.option("--visible/--hidden", "visible", default=None,
              help="Show or hide SOLIDWORKS (only when this harness starts it).")
@click.pass_context
def cli(ctx, as_json, visible):
    ctx.ensure_object(dict)
    ctx.obj["json"] = as_json
    ctx.obj["visible"] = visible
    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)


# ----------------------------------------------------------------------
# project group
# ----------------------------------------------------------------------
@cli.group("project")
def project_group():
    """Document lifecycle: new, open, save, close, list, status."""


@project_group.command("status")
@click.option("--doc", "doc_title", default=None, help="Document title (default: active).")
@click.pass_context
def project_status(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        info = {
            "title": call(model, "GetTitle"),
            "type": {1: "part", 2: "assembly", 3: "drawing"}.get(call(model, "GetType")),
            "path": call(model, "GetPathName") or "",
        }
        _emit(ctx, info, lambda d: click.echo(
            f"{d['title']} [{d['type']}] {d['path']}".strip()))
    except Exception as e:
        if ctx.obj.get("json"):
            click.echo(json.dumps({"error": str(e)}))
            return
        raise click.ClickException(str(e))


@project_group.command("new")
@click.option("--kind", type=click.Choice(["part", "assembly", "drawing"]),
              default="part", show_default=True)
@click.option("--template", "template", default=None, help="Template .prtdot/.asmdot/.drwdot path.")
@click.pass_context
def project_new(ctx, kind, template):
    if ctx.obj.get("visible") is not None:
        backend().connect(visible=ctx.obj["visible"])
    try:
        tpl = template or find_template(kind)
        info = project_mod.new_document(backend(), kind=kind, template=tpl)
        info["template"] = tpl
        _remember(backend().get_document(info["title"]))
        _emit(ctx, info, lambda d: click.echo(
            f"Created {d['type']} '{d['title']}' from {d.get('template') or '?'}"))
    except Exception as e:
        _fail(ctx, e)


@project_group.command("open")
@click.argument("path")
@click.option("--read-only", is_flag=True, help="Open silently/read-only.")
@click.pass_context
def project_open(ctx, path, read_only):
    try:
        info = project_mod.open_document(backend(), path, read_only=read_only)
        _remember(backend().get_document(info["title"]))
        _emit(ctx, info, lambda d: click.echo(f"Opened '{d['title']}' ({d['path']})"))
    except Exception as e:
        _fail(ctx, e)


@project_group.command("save")
@click.option("--doc", "doc_title", default=None)
@click.option("--as", "as_path", default=None, help="Save as this path (SaveAs3).")
@click.pass_context
def project_save(ctx, doc_title, as_path):
    try:
        model = _resolve_doc(doc_title)
        if as_path:
            info = project_mod.save_as(backend(), model, as_path)
        else:
            info = project_mod.save_document(backend(), model)
        _emit(ctx, info, lambda d: click.echo(f"Saved '{d['title']}' -> {d['path']}"))
    except Exception as e:
        _fail(ctx, e)


@project_group.command("close")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def project_close(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        info = project_mod.close_document(backend(), model)
        if session_mod.get_active() == info["closed"]:
            session_mod.set_active(None)
        _emit(ctx, info, lambda d: click.echo(f"Closed '{d['closed']}'"))
    except Exception as e:
        _fail(ctx, e)


@project_group.command("list")
@click.pass_context
def project_list(ctx):
    try:
        docs = project_mod.list_documents(backend())
        _emit(ctx, {"documents": docs}, lambda d: _print_docs(d["documents"]))
    except Exception as e:
        _fail(ctx, e)


def _print_docs(docs):
    if not docs:
        click.echo("No documents open in SOLIDWORKS.")
        return
    for d in docs:
        click.echo(f"{d['title']}\t[{d['type']}]\t{d.get('path') or ''}")


# ----------------------------------------------------------------------
# inspect group
# ----------------------------------------------------------------------
@cli.group("inspect")
def inspect_group():
    """Read-only inspection: features, mass, bounding box, bodies."""


@inspect_group.command("features")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def inspect_features(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        feats = backend().features(model)
        _emit(ctx, {"features": feats}, lambda d: _print_features(d["features"]))
    except Exception as e:
        _fail(ctx, e)


def _print_features(feats):
    if not feats:
        click.echo("No features.")
        return
    for f in feats:
        click.echo(f"{f['name']}\t({f['type']})")


@inspect_group.command("mass")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def inspect_mass(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        mp = backend().mass_properties(model)
        _emit(ctx, mp, lambda d: click.echo(
            f"Volume {d['volume_mm3']:,.3f} mm^3 | Area {d['surface_area_m2'] * 1e6:,.1f} mm^2"
            f" | COM {['%.3f' % v for v in d['center_of_mass_mm']]} mm"))
    except Exception as e:
        _fail(ctx, e)


@inspect_group.command("bbox")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def inspect_bbox(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        bb = backend().bounding_box(model)
        if bb is None:
            _fail(ctx, RuntimeError("No solid body (empty or surface-only document)."))
            return
        _emit(ctx, bb, lambda d: click.echo(
            f"Size {d['size_mm'][0]:.3f} x {d['size_mm'][1]:.3f} x {d['size_mm'][2]:.3f} mm "
            f"| X[{d['xmin_mm']:.3f},{d['xmax_mm']:.3f}] "
            f"Y[{d['ymin_mm']:.3f},{d['ymax_mm']:.3f}] "
            f"Z[{d['zmin_mm']:.3f},{d['zmax_mm']:.3f}]"))
    except Exception as e:
        _fail(ctx, e)


@inspect_group.command("bodies")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def inspect_bodies(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        count = backend().body_count(model)
        bb = backend().bounding_box(model)
        _emit(ctx, {"body_count": count, "bbox": bb},
              lambda d: click.echo(f"{d['body_count']} solid bodie(s)"))
    except Exception as e:
        _fail(ctx, e)


# ----------------------------------------------------------------------
# sketch group
# ----------------------------------------------------------------------
@cli.group("sketch")
def sketch_group():
    """Sketch creation on datum planes. Coordinates are millimetres."""


@sketch_group.command("rectangle")
@click.option("--doc", "doc_title", default=None)
@click.option("--plane", default="Front Plane", show_default=True)
@click.option("--x", "x_mm", type=float, default=0.0, help="Corner X in mm.")
@click.option("--y", "y_mm", type=float, default=0.0, help="Corner Y in mm.")
@click.option("--width", "w_mm", type=float, required=True)
@click.option("--height", "h_mm", type=float, required=True)
@click.option("--centered", is_flag=True, help="Centre the rectangle at the origin.")
@click.pass_context
def sketch_rectangle(ctx, doc_title, plane, x_mm, y_mm, w_mm, h_mm, centered):
    try:
        model = _resolve_doc(doc_title)
        backend().start_sketch(model, plane)
        if centered:
            x_mm, y_mm = -w_mm / 2.0, -h_mm / 2.0
        backend().add_rectangle(model, x_mm, y_mm, w_mm, h_mm)
        backend().end_sketch(model)
        name = backend().last_sketch_name(model)
        _emit(ctx, {"sketch": name, "plane": plane,
                    "x_mm": x_mm, "y_mm": y_mm, "width_mm": w_mm, "height_mm": h_mm},
              lambda d: click.echo(f"Rectangle sketch '{d['sketch']}' on {d['plane']}"))
    except Exception as e:
        _fail(ctx, e)


@sketch_group.command("circle")
@click.option("--doc", "doc_title", default=None)
@click.option("--plane", default="Front Plane", show_default=True)
@click.option("--cx", type=float, default=0.0)
@click.option("--cy", type=float, default=0.0)
@click.option("--radius", "r_mm", type=float, required=True)
@click.pass_context
def sketch_circle(ctx, doc_title, plane, cx, cy, r_mm):
    try:
        model = _resolve_doc(doc_title)
        backend().start_sketch(model, plane)
        backend().add_circle(model, cx, cy, r_mm)
        backend().end_sketch(model)
        name = backend().last_sketch_name(model)
        _emit(ctx, {"sketch": name, "plane": plane, "cx_mm": cx, "cy_mm": cy,
                    "radius_mm": r_mm},
              lambda d: click.echo(f"Circle sketch '{d['sketch']}' r={d['radius_mm']}mm"))
    except Exception as e:
        _fail(ctx, e)


@sketch_group.command("profile")
@click.option("--doc", "doc_title", default=None)
@click.option("--plane", default="Front Plane", show_default=True)
@click.option("--points", "points", required=True,
              help="Semicolon list 'x1,y1;x2,y2;...' in mm. Closed automatically.")
@click.option("--axis", is_flag=True, help="Also add a centreline axis (x=0).")
@click.pass_context
def sketch_profile(ctx, doc_title, plane, points, axis):
    try:
        pts = []
        for chunk in points.split(";"):
            chunk = chunk.strip()
            if not chunk:
                continue
            xs, ys = chunk.split(",")
            pts.append((float(xs), float(ys)))
        if len(pts) < 2:
            raise ValueError("--points needs at least 2 points")
        model = _resolve_doc(doc_title)
        backend().start_sketch(model, plane)
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            backend().add_line(model, x1, y1, x2, y2)
        if axis:
            ys = [p[1] for p in pts]
            backend().add_centerline(model, 0.0, min(ys) - 2.0, 0.0, max(ys) + 2.0)
        backend().end_sketch(model)
        name = backend().last_sketch_name(model)
        _emit(ctx, {"sketch": name, "plane": plane, "points": pts, "axis": axis},
              lambda d: click.echo(f"Profile sketch '{d['sketch']}' ({len(d['points'])} pts)"))
    except Exception as e:
        _fail(ctx, e)


# ----------------------------------------------------------------------
# feature group
# ----------------------------------------------------------------------
@cli.group("feature")
def feature_group():
    """Solid features: extrude, cut, revolve, fillet, chamfer, patterns."""


@feature_group.command("box")
@click.option("--doc", "doc_title", default=None)
@click.option("--length", "l_mm", type=float, required=True)
@click.option("--width", "w_mm", type=float, required=True)
@click.option("--depth", "d_mm", type=float, required=True)
@click.option("--centered", is_flag=True)
@click.pass_context
def feature_box(ctx, doc_title, l_mm, w_mm, d_mm, centered):
    """One-shot box: rectangle sketch + boss-extrude."""
    try:
        model = _resolve_doc(doc_title)
        backend().start_sketch(model, "Front Plane")
        if centered:
            x, y = -l_mm / 2.0, -w_mm / 2.0
        else:
            x, y = 0.0, 0.0
        backend().add_rectangle(model, x, y, l_mm, w_mm)
        backend().end_sketch(model)
        sk = backend().last_sketch_name(model)
        feat = backend().boss_extrude(model, sk, d_mm)
        backend().rebuild(model)
        mp = backend().mass_properties(model)
        bb = backend().bounding_box(model)
        _emit(ctx, {"feature": feat.Name, "sketch": sk,
                    "volume_mm3": mp["volume_mm3"], "bbox_mm": bb},
              lambda d: click.echo(
                  f"Box '{d['feature']}' vol={d['volume_mm3']:,.1f} mm^3"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("extrude")
@click.option("--doc", "doc_title", default=None)
@click.option("--sketch", "sketch_name", required=True)
@click.option("--depth", "depth_mm", type=float, required=True)
@click.option("--reverse", is_flag=True)
@click.pass_context
def feature_extrude(ctx, doc_title, sketch_name, depth_mm, reverse):
    try:
        model = _resolve_doc(doc_title)
        feat = backend().boss_extrude(model, sketch_name, depth_mm, reverse=reverse)
        backend().rebuild(model)
        _emit(ctx, {"feature": feat.Name, "depth_mm": depth_mm},
              lambda d: click.echo(f"Boss-Extrude '{d['feature']}' depth={d['depth_mm']}mm"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("cut")
@click.option("--doc", "doc_title", default=None)
@click.option("--sketch", "sketch_name", required=True)
@click.option("--depth", "depth_mm", type=float, default=None,
              help="Blind depth in mm (default: through-all).")
@click.pass_context
def feature_cut(ctx, doc_title, sketch_name, depth_mm):
    try:
        model = _resolve_doc(doc_title)
        feat = backend().cut_extrude(model, sketch_name, depth_mm=depth_mm,
                                     through_all=depth_mm is None)
        backend().rebuild(model)
        mp = backend().mass_properties(model)
        _emit(ctx, {"feature": feat.Name, "volume_mm3": mp["volume_mm3"]},
              lambda d: click.echo(f"Cut '{d['feature']}' vol={d['volume_mm3']:,.1f} mm^3"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("revolve")
@click.option("--doc", "doc_title", default=None)
@click.option("--sketch", "sketch_name", required=True)
@click.option("--degrees", type=float, default=360.0, show_default=True)
@click.pass_context
def feature_revolve(ctx, doc_title, sketch_name, degrees):
    try:
        model = _resolve_doc(doc_title)
        feat = backend().revolve(model, sketch_name, degrees)
        backend().rebuild(model)
        mp = backend().mass_properties(model)
        _emit(ctx, {"feature": feat.Name, "degrees": degrees,
                    "volume_mm3": mp["volume_mm3"]},
              lambda d: click.echo(f"Revolve '{d['feature']}' vol={d['volume_mm3']:,.1f} mm^3"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("fillet")
@click.option("--doc", "doc_title", default=None)
@click.option("--point", "points", multiple=True, required=True,
              help="'x,y,z' in mm on an edge. Repeat for several edges.")
@click.option("--radius", "radius_mm", type=float, required=True)
@click.pass_context
def feature_fillet(ctx, doc_title, points, radius_mm):
    try:
        pts = [_parse_point(p) for p in points]
        model = _resolve_doc(doc_title)
        feat = backend().fillet_edges(model, pts, radius_mm)
        backend().rebuild(model)
        _emit(ctx, {"feature": feat.Name, "radius_mm": radius_mm, "edges": len(pts)},
              lambda d: click.echo(f"Fillet '{d['feature']}' R{d['radius_mm']}mm"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("chamfer")
@click.option("--doc", "doc_title", default=None)
@click.option("--point", "points", multiple=True, required=True)
@click.option("--distance", "dist_mm", type=float, required=True)
@click.option("--angle", "angle_deg", type=float, default=45.0, show_default=True)
@click.pass_context
def feature_chamfer(ctx, doc_title, points, dist_mm, angle_deg):
    try:
        pts = [_parse_point(p) for p in points]
        model = _resolve_doc(doc_title)
        feat = backend().chamfer_edges(model, pts, dist_mm, angle_deg)
        backend().rebuild(model)
        _emit(ctx, {"feature": feat.Name, "distance_mm": dist_mm},
              lambda d: click.echo(f"Chamfer '{d['feature']}' {d['distance_mm']}mm"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("drawer")
@click.option("--doc", "doc_title", default=None)
@click.option("--length", "l_mm", type=float, required=True, help="Base length (X) in mm.")
@click.option("--width", "w_mm", type=float, required=True, help="Base width (depth) in mm.")
@click.option("--wall", "wall_mm", type=float, required=True, help="Side/back wall height in mm.")
@click.option("--front", "front_mm", type=float, required=True, help="Front panel height in mm.")
@click.option("--thickness", "t_mm", type=float, default=1.5, show_default=True)
@click.option("--radius", "r_mm", type=float, default=1.5, show_default=True)
@click.option("--inset", is_flag=True, help="Front panel inside the side walls (default: overlay).")
@click.pass_context
def feature_drawer(ctx, doc_title, l_mm, w_mm, wall_mm, front_mm, t_mm, r_mm, inset):
    """Sheet-metal drawer box: base flange + 4 edge flanges."""
    try:
        model = _resolve_doc(doc_title)
        info = backend().sheet_metal_drawer(
            model, l_mm, w_mm, wall_mm, front_mm, t_mm, r_mm,
            overlay=not inset)
        _emit(ctx, info, lambda d: click.echo(
            f"Drawer '{d['features'][0]}' vol={d['volume_mm3']:,.1f} mm^3 "
            f"(expected {d['expected_volume_mm3']:,.1f}, diff "
            f"{d['volume_diff_mm3']:+,.2f}) bbox "
            f"{['%.1f' % v for v in d['bbox_mm']['size_mm']]}"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("pattern-linear")
@click.option("--doc", "doc_title", default=None)
@click.option("--feature", "feature_name", required=True)
@click.option("--direction", "direction_name", default="",
              help="Direction edge/axis/feature name (optional).")
@click.option("--count", type=int, required=True)
@click.option("--spacing", "spacing_mm", type=float, required=True)
@click.pass_context
def feature_pattern_linear(ctx, doc_title, feature_name, direction_name, count, spacing_mm):
    try:
        model = _resolve_doc(doc_title)
        feat = backend().linear_pattern(model, feature_name, direction_name, count, spacing_mm)
        backend().rebuild(model)
        _emit(ctx, {"feature": feat.Name, "count": count, "spacing_mm": spacing_mm},
              lambda d: click.echo(f"LinearPattern '{d['feature']}' x{d['count']}"))
    except Exception as e:
        _fail(ctx, e)


@feature_group.command("pattern-circular")
@click.option("--doc", "doc_title", default=None)
@click.option("--feature", "feature_name", required=True)
@click.option("--axis", "axis_name", default="")
@click.option("--count", type=int, required=True)
@click.option("--angle", "angle_deg", type=float, default=360.0, show_default=True)
@click.pass_context
def feature_pattern_circular(ctx, doc_title, feature_name, axis_name, count, angle_deg):
    try:
        model = _resolve_doc(doc_title)
        feat = backend().circular_pattern(model, feature_name, axis_name, count, angle_deg)
        backend().rebuild(model)
        _emit(ctx, {"feature": feat.Name, "count": count},
              lambda d: click.echo(f"CircularPattern '{d['feature']}' x{d['count']}"))
    except Exception as e:
        _fail(ctx, e)


def _parse_point(text):
    parts = [float(v) for v in text.split(",")]
    if len(parts) != 3:
        raise ValueError(f"point must be 'x,y,z', got {text!r}")
    return tuple(parts)


# ----------------------------------------------------------------------
# export group
# ----------------------------------------------------------------------
@cli.group("export")
def export_group():
    """Export the active document. The real SOLIDWORKS writes the file."""


@export_group.command("file")
@click.argument("out_path")
@click.option("--doc", "doc_title", default=None)
@click.option("--overwrite", is_flag=True)
@click.pass_context
def export_file(ctx, out_path, doc_title, overwrite):
    try:
        if os.path.isfile(out_path) and not overwrite:
            raise click.ClickException(
                f"{out_path} exists. Pass --overwrite to replace it.")
        model = _resolve_doc(doc_title)
        backend().rebuild(model)
        info = export_mod.export_document(backend(), model, out_path)
        _emit(ctx, info, lambda d: click.echo(
            f"Exported {d['format'].upper()}: {d['output']} ({d['size_bytes']:,} bytes)"))
    except click.ClickException:
        raise
    except Exception as e:
        _fail(ctx, e)


@export_group.command("screenshot")
@click.argument("out_path")
@click.option("--doc", "doc_title", default=None)
@click.option("--view", default="Isometric", show_default=True)
@click.option("--width", type=int, default=1200)
@click.option("--height", type=int, default=900)
@click.option("--overwrite", is_flag=True)
@click.pass_context
def export_screenshot(ctx, out_path, doc_title, view, width, height, overwrite):
    try:
        if os.path.isfile(out_path) and not overwrite:
            raise click.ClickException(f"{out_path} exists. Pass --overwrite.")
        model = _resolve_doc(doc_title)
        info = export_mod.capture_view(backend(), model, out_path,
                                       width=width, height=height, view=view)
        if not info["ok"]:
            raise RuntimeError("SOLIDWORKS SaveBMP failed (no graphics?).")
        _emit(ctx, info, lambda d: click.echo(
            f"Screenshot: {d['output']} ({d['size_bytes']:,} bytes, view={d['view']})"))
    except click.ClickException:
        raise
    except Exception as e:
        _fail(ctx, e)


# ----------------------------------------------------------------------
# session / app group
# ----------------------------------------------------------------------
@cli.command("status")
@click.pass_context
def app_status(ctx):
    """Show SOLIDWORKS location, templates and open documents."""
    try:
        exe = find_exe()
        docs = backend().documents() if exe else []
        data = {
            "solidworks_exe": exe,
            "templates": {k: find_template(k) for k in ("part", "assembly", "drawing")},
            "documents": docs,
            "active_document": session_mod.get_active(),
        }
        _emit(ctx, data, lambda d: _print_status(d))
    except Exception as e:
        _fail(ctx, e)


def _print_status(d):
    click.echo(f"SOLIDWORKS: {d['solidworks_exe'] or 'NOT FOUND'}")
    for kind, tpl in d["templates"].items():
        click.echo(f"  {kind} template: {tpl or 'NOT FOUND'}")
    click.echo(f"Active (remembered): {d['active_document'] or '(none)'}")
    _print_docs(d["documents"])


@cli.command("undo")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def app_undo(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        ok = backend().undo(model)
        _emit(ctx, {"undone": ok}, lambda d: click.echo("Undo sent."))
    except Exception as e:
        _fail(ctx, e)


@cli.command("redo")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def app_redo(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        ok = backend().redo(model)
        _emit(ctx, {"redone": ok}, lambda d: click.echo("Redo sent."))
    except Exception as e:
        _fail(ctx, e)


@cli.command("rebuild")
@click.option("--doc", "doc_title", default=None)
@click.pass_context
def app_rebuild(ctx, doc_title):
    try:
        model = _resolve_doc(doc_title)
        backend().rebuild(model)
        _emit(ctx, {"rebuilt": call(model, "GetTitle")},
              lambda d: click.echo(f"Rebuilt '{d['rebuilt']}'"))
    except Exception as e:
        _fail(ctx, e)


# ----------------------------------------------------------------------
# REPL
# ----------------------------------------------------------------------
@cli.command("repl")
@click.pass_context
def repl(ctx):
    """Interactive REPL (default when no subcommand is given)."""
    from cli_anything.solidworks.utils.repl_skin import ReplSkin

    skin = ReplSkin("solidworks", version=VERSION)
    skin.print_banner()
    pt_session = skin.create_prompt_session()
    commands = {
        "project new|open|save|list|status": "document lifecycle",
        "inspect features|mass|bbox|bodies": "read the model",
        "sketch rectangle|circle|profile": "make sketches (mm)",
        "feature box|extrude|cut|revolve|fillet|chamfer|pattern-*": "solid features",
        "export file|export screenshot": "write STEP/STL/PDF/BMP ...",
        "status | undo | redo | rebuild": "app-level actions",
        "help": "this list",
        "quit / exit": "leave REPL (SOLIDWORKS stays open)",
    }
    skin.help(commands)
    while True:
        try:
            active = session_mod.get_active() or ""
            line = skin.get_input(pt_session, project_name=active)
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        low = line.lower()
        if low in ("quit", "exit"):
            break
        if low == "help":
            skin.help(commands)
            continue
        import shlex
        try:
            argv = shlex.split(line)
        except ValueError as e:
            skin.error(f"Bad quoting: {e}")
            continue
        # run through the same Click tree, capturing output
        from click.testing import CliRunner
        runner = CliRunner()
        # force non-json inside REPL for readability
        result = runner.invoke(cli, argv, catch_exceptions=False)
        out = (result.output or "").strip()
        if result.exit_code == 0:
            if out:
                skin.info(out.replace("\n", "\n  "))
        else:
            skin.error(out or f"exit {result.exit_code}")
    skin.print_goodbye()


def _fail(ctx, exc):
    msg = str(exc)
    if ctx.obj.get("json"):
        click.echo(json.dumps({"error": msg}, ensure_ascii=False))
        return
    raise click.ClickException(msg)


def main():
    try:
        cli()
    except click.ClickException as e:
        click.echo(f"Error: {e.format_message()}", err=True)
        sys.exit(getattr(e, "exit_code", 1) or 1)


if __name__ == "__main__":
    main()
