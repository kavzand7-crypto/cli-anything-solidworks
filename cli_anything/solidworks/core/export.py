"""Export/render SOLIDWORKS documents. Delegates to the real backend."""
import os

from cli_anything.solidworks.utils.sw_backend import call


def export_document(backend, model, out_path):
    ext = os.path.splitext(out_path)[1].lower()
    if ext not in (".sldprt", ".sldasm", ".slddrw", ".step", ".stp",
                   ".iges", ".igs", ".stl", ".x_t", ".x_b", ".pdf",
                   ".dxf", ".dwg", ".eprt", ".edrw"):
        raise ValueError(
            f"Unsupported export extension {ext!r}. Use .SLDPRT/.STEP/.STL/"
            ".IGES/.PDF/.DXF etc. (SOLIDWORKS decides by extension).")
    backend.export(model, out_path)
    size = os.path.getsize(out_path) if os.path.isfile(out_path) else 0
    return {"output": out_path, "format": ext.lstrip("."), "size_bytes": size,
            "title": call(model, "GetTitle")}


def capture_view(backend, model, out_path, width=1200, height=900, view="Isometric"):
    backend.set_view(model, view)
    ok = backend.save_bmp(model, out_path, width=width, height=height, view=view)
    size = os.path.getsize(out_path) if os.path.isfile(out_path) else 0
    return {"output": out_path, "view": view, "ok": bool(ok), "size_bytes": size}
