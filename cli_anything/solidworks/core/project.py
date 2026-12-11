"""Project (document) operations for SOLIDWORKS: new/open/save/close/list."""
import os


from cli_anything.solidworks.utils.sw_backend import call


def new_document(backend, kind="part", template=None):
    model = backend.new_document(kind=kind, template=template)
    title = call(model, "GetTitle")
    return {"title": title, "type": kind,
            "template": template,
            "path": call(model, "GetPathName") or ""}


def open_document(backend, path, read_only=False):
    model = backend.open_document(path, read_only=read_only)
    return {"title": call(model, "GetTitle"),
            "path": call(model, "GetPathName") or path}


def save_document(backend, model):
    backend.save(model)
    return {"title": call(model, "GetTitle"),
            "path": call(model, "GetPathName") or ""}


def save_as(backend, model, path):
    backend.save_as(model, path)
    return {"title": call(model, "GetTitle"), "path": path}


def close_document(backend, model):
    title = backend.close_document(model)
    return {"closed": title}


def list_documents(backend):
    return backend.documents()
