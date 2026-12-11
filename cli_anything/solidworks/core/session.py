"""Lightweight session/state for the SOLIDWORKS harness.

The real state lives inside SOLIDWORKS itself (the open document).
This module only remembers which document the agent is working on and
keeps a small JSON sidecar so REPL and one-shot commands agree.
"""
import json
import os


def _state_path():
    base = os.environ.get("CLI_ANYTHING_SOLIDWORKS_HOME") or os.path.join(
        os.path.expanduser("~"), ".cli-anything-solidworks")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "session.json")


def load_state():
    path = _state_path()
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"active_document": None, "history": []}


def save_state(state):
    path = _state_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
    return state


def set_active(title):
    state = load_state()
    state["active_document"] = title
    if title:
        state.setdefault("history", []).append(title)
    return save_state(state)


def get_active():
    return load_state().get("active_document")
