#
# This file is part of the Buildings and Habitats object Model (BHoM)
# Copyright (c) 2015 - 2026, the respective contributors. All rights reserved.
#
# Each contributor holds copyright over their respective contributions.
# The project versioning (Git) records all such contribution source information.
#
#
# The BHoM is free software: you can redistribute it and/or modify
# it under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation, either version 3.0 of the License, or
# (at your option) any later version.
#
# The BHoM is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
#



"""Open models: find one by guid or name, list them, create, open, save, close and activate them.

Every RFEM call that takes no model id acts on the model whose window is in front, and that can
change between two API connections. So the tools name their model (guid or name), it is resolved to
a guid here with one get_model_list call, and the guid goes into every call (see guard.ScopedApplication).

RFEM_MCP_PROTECTED_MODELS (names or guids separated by ';') lists models no tool may change.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import RfemError

MODEL_EXTENSION = ".rf6"


@dataclass(frozen=True)
class ModelRef:
    name: str
    guid: str
    path: str

    def as_dict(self) -> dict[str, str]:
        return {"name": self.name, "guid": self.guid, "path": self.path}


def protected_models() -> list[str]:
    raw = os.environ.get("RFEM_MCP_PROTECTED_MODELS", "")
    return [p.strip() for p in raw.split(";") if p.strip()]


def _strip_ext(name: str) -> str:
    return name[:-len(MODEL_EXTENSION)] if name.lower().endswith(MODEL_EXTENSION) else name


def is_protected(model: ModelRef, protected: list[str] | None = None) -> bool:
    keys = {model.guid.lower(), model.name.lower(), _strip_ext(model.name).lower()}
    if model.path:
        keys.add(os.path.normcase(os.path.normpath(model.path)))
    for p in protected if protected is not None else protected_models():
        if p.lower() in keys or os.path.normcase(os.path.normpath(p)) in keys:
            return True
    return False


def open_models(app: Any) -> list[ModelRef]:
    """1 API request."""
    return [ModelRef(m.name, m.guid, m.path) for m in app.get_model_list().model_info]


def _describe(models: list[ModelRef]) -> str:
    return "; ".join(f"'{m.name}' ({m.guid})" for m in models) or "none"


def find_model(models: list[ModelRef], model: str) -> ModelRef:
    """Match `model` to an open model: guid first, then path, then name (case-insensitive, .rf6 optional)."""
    text = (model or "").strip()
    if not text:
        raise RfemError("Name the model: its guid or name, as list_models shows them.")
    low = text.lower()
    for m in models:
        if m.guid.lower() == low:
            return m
    norm = os.path.normcase(os.path.normpath(text))
    by_path = [m for m in models if m.path and os.path.normcase(os.path.normpath(m.path)) == norm]
    if len(by_path) == 1:
        return by_path[0]
    by_name = [m for m in models if m.name.lower() == low or _strip_ext(m.name).lower() == _strip_ext(low)]
    if len(by_name) == 1:
        return by_name[0]
    if len(by_name) > 1:
        raise RfemError(f"More than one open model is named '{text}': {_describe(by_name)}. Use its guid.")
    raise RfemError(f"No open model matches '{text}'. Open models: {_describe(models)}.")


def resolve(app: Any, model: str, for_write: bool) -> ModelRef:
    """1 API request. Refuses a protected model when for_write."""
    found = find_model(open_models(app), model)
    if for_write and is_protected(found):
        raise RfemError(f"Model '{found.name}' ({found.guid}) is protected (RFEM_MCP_PROTECTED_MODELS): "
                        "this server will not change, calculate, save or close it.")
    return found


# ------------------------------------------------------------------
# Tool bodies. `app` is a guard.ScopedApplication.
# ------------------------------------------------------------------

def list_models(app: Any) -> dict[str, Any]:
    """2 API requests."""
    models = open_models(app)
    active = app.get_active_model().guid
    return {"count": len(models),
            "models": [{**m.as_dict(), "active": m.guid == active, "protected": is_protected(m)} for m in models],
            "note": "Name a model by guid or name in the model argument of any tool."}


def create_model(app: Any, name: str, template_path: str | None = None) -> dict[str, Any]:
    """2 API requests."""
    name = (name or "").strip()
    if not name:
        raise RfemError("Give the new model a name.")
    if template_path and not Path(template_path).is_file():
        raise RfemError(f"Template '{template_path}' does not exist.")
    before = open_models(app)
    clash = [m for m in before if _strip_ext(m.name).lower() == _strip_ext(name).lower()]
    new_id = app.create_model(name=name, template_path=template_path or None)
    out: dict[str, Any] = {"created": {"name": name, "guid": new_id.guid}}
    if clash:
        out["warning"] = (f"Another open model already has this name ({_describe(clash)}): name the new one by "
                          "its guid.")
    return out


def open_model(app: Any, path: str) -> dict[str, Any]:
    """2 API requests."""
    p = Path(path or "")
    if not p.is_file():
        raise RfemError(f"Model file '{path}' does not exist.")
    new_id = app.open_model(path=str(p.resolve()))
    opened = next((m for m in open_models(app) if m.guid == new_id.guid), None)
    return {"opened": opened.as_dict() if opened else {"guid": new_id.guid, "path": str(p.resolve())}}


def save_model(app: Any, path: str | None = None, results: bool | None = None,
               fe_mesh: bool | None = None) -> dict[str, Any]:
    """2 API requests. Saves the bound model, to `path` if given (Save As), else to its own file."""
    model = app.model
    target: str | None = None
    if path:
        p = Path(path)
        if p.suffix.lower() != MODEL_EXTENSION:
            raise RfemError(f"The path must end with {MODEL_EXTENSION}: '{path}'.")
        if not p.parent.is_dir():
            raise RfemError(f"Folder '{p.parent}' does not exist.")
        target = str(p.resolve())
    elif not model.path:
        raise RfemError(f"Model '{model.name}' has never been saved: give a path ending in {MODEL_EXTENSION}.")
    app.save_model(path=target, results=results, fe_mesh=fe_mesh)
    after = next((m for m in open_models(app) if m.guid == model.guid), None)
    return {"saved": after.as_dict() if after else {**model.as_dict(), "path": target or model.path}}


def close_model(app: Any, save_changes: bool) -> dict[str, Any]:
    """1 API request."""
    app.close_model(save_changes=bool(save_changes))
    return {"closed": app.model.as_dict(), "saved_changes": bool(save_changes)}


def set_active_model(app: Any) -> dict[str, Any]:
    """2 API requests."""
    app.set_active_model()
    active = app.get_active_model().guid
    return {"active": app.model.as_dict(), "confirmed": active == app.model.guid,
            "note": "RFEM may bring another window to the front on the next API connection; tools here always "
                    "take an explicit model, so this only matters to clients that use the active model."}
