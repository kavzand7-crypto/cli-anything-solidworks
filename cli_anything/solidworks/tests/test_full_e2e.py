"""E2E tests — invoke the REAL SOLIDWORKS backend (HARNESS Phase 5).

No graceful degradation: if SOLIDWORKS is missing these FAIL, they do
not skip. Artifacts are printed for manual inspection.
"""
import json
import math
import os
import shutil
import subprocess
import sys

import pytest

from cli_anything.solidworks.utils.sw_backend import SolidWorksSession

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "e2e_out")
OUT = os.path.abspath(OUT)
os.makedirs(OUT, exist_ok=True)


def _resolve_cli(name):
    """Resolve installed CLI command; falls back to python -m for dev."""
    force = os.environ.get("CLI_ANYTHING_FORCE_INSTALLED", "").strip() == "1"
    path = shutil.which(name)
    if path:
        print(f"[_resolve_cli] Using installed command: {path}")
        return [path]
    if force:
        raise RuntimeError(f"{name} not found in PATH. Install with: pip install -e .")
    module = name.replace("cli-anything-", "cli_anything.") + "." + name.split("-")[-1] + "_cli"
    print(f"[_resolve_cli] Falling back to: {sys.executable} -m {module}")
    return [sys.executable, "-m", module]


@pytest.fixture(scope="module")
def backend():
    b = SolidWorksSession()
    b.connect()
    yield b
    # NEVER exit the user's instance; only release our reference.
    b.disconnect()


def _close_title(backend, title):
    try:
        backend.sw.CloseDoc(title)
    except Exception:
        pass


class TestBoxWorkflow:
    def test_box_volume_and_bbox(self, backend):
        model = backend.new_document("part")
        title = model.GetTitle() if callable(getattr(model, "GetTitle", None)) else model.GetTitle
        try:
            backend.start_sketch(model, "Front Plane")
            backend.add_rectangle(model, -10, -5, 20, 10)
            backend.end_sketch(model)
            sk = backend.last_sketch_name(model)
            feat = backend.boss_extrude(model, sk, 15)
            backend.rebuild(model)
            mp = backend.mass_properties(model)
            print(f"\n  SLDPRT workflow feature: {feat.Name}")
            assert abs(mp["volume_mm3"] - 3000.0) < 1.0, mp
            bb = backend.bounding_box(model)
            assert bb["size_mm"] == pytest.approx([20, 10, 15], abs=0.01)
            path = os.path.join(OUT, "e2e_box.SLDPRT")
            backend.save_as(model, path)
            assert os.path.getsize(path) > 1000
            print(f"\n  SLDPRT: {path} ({os.path.getsize(path):,} bytes)")
            step = os.path.join(OUT, "e2e_box.STEP")
            backend.export(model, step)
            assert os.path.getsize(step) > 500
            print(f"  STEP: {step} ({os.path.getsize(step):,} bytes)")
            bmp = os.path.join(OUT, "e2e_box.bmp")
            assert backend.save_bmp(model, bmp)
            with open(bmp, "rb") as f:
                assert f.read(2) == b"BM"
            print(f"  BMP: {bmp} ({os.path.getsize(bmp):,} bytes)")
        finally:
            _close_title(backend, title)

    def test_circle_cut_through_all(self, backend):
        model = backend.new_document("part")
        title = model.GetTitle() if callable(getattr(model, "GetTitle", None)) else model.GetTitle
        try:
            backend.start_sketch(model, "Front Plane")
            backend.add_rectangle(model, -10, -5, 20, 10)
            backend.end_sketch(model)
            backend.boss_extrude(model, backend.last_sketch_name(model), 15)
            backend.start_sketch(model, "Front Plane")
            backend.add_circle(model, 0, 0, 3)
            backend.end_sketch(model)
            feat = backend.cut_extrude(model, backend.last_sketch_name(model),
                                       through_all=True)
            backend.rebuild(model)
            mp = backend.mass_properties(model)
            expected = 3000 - math.pi * 3 ** 2 * 15
            print(f"\n  Cut feature: {feat.Name} vol={mp['volume_mm3']:.2f} expected={expected:.2f}")
            assert abs(mp["volume_mm3"] - expected) < 1.0
        finally:
            _close_title(backend, title)


class TestRevolveWorkflow:
    def test_revolve_annulus(self, backend):
        model = backend.new_document("part")
        title = model.GetTitle() if callable(getattr(model, "GetTitle", None)) else model.GetTitle
        try:
            backend.start_sketch(model, "Front Plane")
            sm = model.SketchManager
            backend.add_rectangle(model, 5, 0, 10, 10)
            backend.add_centerline(model, 0, -2, 0, 12)
            backend.end_sketch(model)
            feat = backend.revolve(model, backend.last_sketch_name(model), 360)
            backend.rebuild(model)
            mp = backend.mass_properties(model)
            expected = math.pi * (15 ** 2 - 5 ** 2) * 10
            print(f"\n  Revolve feature: {feat.Name} vol={mp['volume_mm3']:.2f} expected={expected:.2f}")
            assert abs(mp["volume_mm3"] - expected) < 5.0
        finally:
            _close_title(backend, title)


class TestCLISubprocess:
    CLI_BASE = _resolve_cli("cli-anything-solidworks")

    def _run(self, args, check=True):
        return subprocess.run(self.CLI_BASE + args, capture_output=True,
                              text=True, check=check, timeout=600)

    def test_help(self):
        r = self._run(["--help"])
        assert r.returncode == 0
        assert "project" in r.stdout

    def test_box_workflow_via_cli(self):
        r = self._run(["--json", "project", "new", "--kind", "part"])
        assert r.returncode == 0, r.stderr[-2000:]
        created = json.loads(r.stdout)
        title = created["title"]
        try:
            r = self._run(["--json", "feature", "box", "--doc", title,
                           "--length", "20", "--width", "10",
                           "--depth", "15", "--centered"])
            assert r.returncode == 0, r.stderr[-2000:]
            data = json.loads(r.stdout)
            assert abs(data["volume_mm3"] - 3000.0) < 1.0

            r = self._run(["--json", "inspect", "mass", "--doc", title])
            assert r.returncode == 0, r.stderr[-2000:]
            assert abs(json.loads(r.stdout)["volume_mm3"] - 3000.0) < 1.0

            step = os.path.join(OUT, "cli_box.STEP")
            r = self._run(["--json", "export", "file", step, "--doc", title,
                           "--overwrite"])
            assert r.returncode == 0, r.stderr[-2000:]
            assert os.path.getsize(step) > 500
            print(f"\n  CLI STEP: {step} ({os.path.getsize(step):,} bytes)")

            bmp = os.path.join(OUT, "cli_box.bmp")
            r = self._run(["--json", "export", "screenshot", bmp, "--doc", title,
                           "--overwrite"])
            assert r.returncode == 0, r.stderr[-2000:]
            with open(bmp, "rb") as f:
                assert f.read(2) == b"BM"
        finally:
            subprocess.run(self.CLI_BASE + ["--json", "project", "close",
                                            "--doc", title],
                           capture_output=True, text=True, timeout=300)
