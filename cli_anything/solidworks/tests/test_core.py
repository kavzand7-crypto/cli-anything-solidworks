"""Unit tests — no SOLIDWORKS required."""
import os

import pytest

from cli_anything.solidworks.core.session import set_active, get_active, load_state
from cli_anything.solidworks.utils.sw_backend import call, find_template, _mm


class _Fake:
    val = 42

    def meth(self, x):
        return x + 1


def test_call_handles_value_member():
    assert call(_Fake(), "val") == 42


def test_call_handles_method_member():
    assert call(_Fake(), "meth", 1) == 2


def test_mm_constant():
    assert _mm == 0.001


@pytest.mark.parametrize("kind,ext", [("part", ".prtdot"),
                                      ("assembly", ".asmdot"),
                                      ("drawing", ".drwdot")])
def test_find_template_resolves(kind, ext):
    tpl = find_template(kind)
    assert tpl, f"no {kind} template found"
    assert tpl.lower().endswith(ext)
    assert os.path.isfile(tpl)


def test_session_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_ANYTHING_SOLIDWORKS_HOME", str(tmp_path))
    set_active("MyPart")
    assert get_active() == "MyPart"
    assert "MyPart" in load_state()["history"]


def test_export_rejects_bad_extension():
    from cli_anything.solidworks.core.export import export_document

    class _B:
        def export(self, m, p):
            pass

        def call(self, o, n, *a):
            return "X"

    with pytest.raises(ValueError):
        export_document(_B(), object(), "x.xyz")
