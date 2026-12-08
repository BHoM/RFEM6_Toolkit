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


"""RFEM objects as plain dicts: find the dlubal.api message class of an object type, convert dicts to
messages and back, and read, create, update and delete objects in one model.

An object is a dict with "object_type" (a name from list_object_types), "no" and the fields of its
message, in SI units, with enum values by name: {"object_type": "node", "no": 1, "coordinate_1": 0.0}.
Loads also need "load_case". Field names, types and enum values: describe_object_type (local).
"""

from __future__ import annotations

import functools
import importlib
import pkgutil
from pathlib import Path
from typing import Any

from .errors import RfemError, describe_grpc_failure
from .naming import object_type_name, resolve_object_type, suggest

RFEM_PACKAGE = "dlubal.api.rfem"
PARENT_FIELD = "load_case"  # loads are numbered within their load case
MAX_ENUM_VALUES = 40
SCALAR_TYPES = {1: "double", 2: "float", 3: "int64", 4: "uint64", 5: "int32", 8: "bool", 9: "string",
                13: "uint32", 17: "sint32", 18: "sint64"}


def _camel(short: str) -> str:
    return "".join(p.capitalize() for p in short.lower().split("_"))


@functools.lru_cache(maxsize=1)
def _module_index() -> dict[str, str]:
    """'member' -> 'dlubal.api.rfem.structure_core.member_pb2', from the package's file names (no imports)."""
    import dlubal.api.rfem as rfem
    root = Path(rfem.__file__).parent
    index: dict[str, str] = {}
    for f in root.rglob("*_pb2.py"):
        rel = f.relative_to(root).with_suffix("")
        index.setdefault(f.stem[:-len("_pb2")], ".".join((RFEM_PACKAGE, *rel.parts)))
    return index


@functools.lru_cache(maxsize=None)
def message_class(object_type: str) -> type:
    """The protobuf message class for an object type name, e.g. 'member' -> Member."""
    short = object_type_name(resolve_object_type(object_type))
    cls_name = _camel(short)
    module = _module_index().get(short.lower())
    if module:
        cls = getattr(importlib.import_module(module), cls_name, None)
        if cls is not None:
            return cls
    import dlubal.api.rfem as rfem
    for info in pkgutil.walk_packages(rfem.__path__, RFEM_PACKAGE + "."):
        if info.name.endswith("_pb2"):
            cls = getattr(importlib.import_module(info.name), cls_name, None)
            if cls is not None and hasattr(cls, "DESCRIPTOR") and "no" in cls.DESCRIPTOR.fields_by_name:
                return cls
    raise RfemError(f"The installed dlubal.api has no object message for '{short.lower()}'.")


def _short(object_type: str) -> str:
    return object_type_name(resolve_object_type(object_type)).lower()


def needs_parent(cls: type) -> bool:
    return PARENT_FIELD in cls.DESCRIPTOR.fields_by_name


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


# ------------------------------------------------------------------
# dict <-> message
# ------------------------------------------------------------------

def to_message(item: dict[str, Any], key_only: bool = False) -> tuple[str, Any]:
    """{"object_type": "node", "no": 1, ...} -> ("node", Node(no=1, ...)). key_only keeps no / load_case."""
    from google.protobuf.json_format import ParseDict, ParseError

    if not isinstance(item, dict):
        raise RfemError(f"Each object must be a dict with object_type and no, not {type(item).__name__}.")
    fields = dict(item)
    object_type = fields.pop("object_type", None)
    if not object_type:
        raise RfemError(f"Object {item} has no object_type (e.g. 'node', 'member', 'nodal_load').")
    short = _short(object_type)
    cls = message_class(short)
    no = fields.get("no")
    if not _whole(no):
        raise RfemError(f"{short} {item}: give its number as 'no' (a whole number from 1).")
    if needs_parent(cls) and not _whole(fields.get(PARENT_FIELD)):
        raise RfemError(f"{short} {no}: loads need 'load_case' (the load case number).")
    if key_only:
        fields = {k: fields[k] for k in ("no", PARENT_FIELD) if k in fields}
    try:
        return short, ParseDict(fields, cls())
    except ParseError as e:
        names = list(cls.DESCRIPTOR.fields_by_name)
        unknown = [k for k in fields if k not in names]
        hint = "".join(f" '{k}':{suggest(k, names) or ' no such field.'}" for k in unknown)
        raise RfemError(f"{short} {no}: {e}.{hint} See describe_object_type('{short}').") from e


def to_dict(message: Any, fields: list[str] | None = None) -> dict[str, Any]:
    from google.protobuf.json_format import MessageToDict
    data = MessageToDict(message, preserving_proto_field_name=True)
    if fields:
        keep = {"no", PARENT_FIELD, *fields}
        data = {k: v for k, v in data.items() if k in keep}
    return data


def _key(short: str, message: Any) -> dict[str, Any]:
    key: dict[str, Any] = {"object_type": short, "no": message.no}
    if needs_parent(type(message)):
        key[PARENT_FIELD] = getattr(message, PARENT_FIELD)
    return key


def _parse_all(objects: list[dict[str, Any]], key_only: bool = False) -> list[tuple[str, Any]]:
    if not objects:
        raise RfemError("Give at least one object.")
    parsed = [to_message(o, key_only) for o in objects]
    seen: set[tuple[Any, ...]] = set()
    for short, msg in parsed:
        k = tuple(_key(short, msg).values())
        if k in seen:
            raise RfemError(f"{short} {msg.no} is listed twice.")
        seen.add(k)
    return parsed


def _with_warnings(app: Any, out: dict[str, Any]) -> dict[str, Any]:
    """Add the warnings RFEM sent with the calls (collected by the client, no API request)."""
    try:
        got = app.pop_warnings()
    except Exception:
        got = None
    if got:
        out["rfem_warnings"] = [str(w) for w in got]
    return out


def _refused(e: Exception, verb: str) -> Exception:
    details = getattr(e, "details", None)
    detail = ((details() if callable(details) else None) or str(e)).strip().rstrip(".")
    known = describe_grpc_failure(str(e), detail)
    if known:
        return RfemError(known)
    return RfemError(f"RFEM refused to {verb} the objects: {detail}. RFEM applies a list in order and does not "
                     f"roll back, so objects before the failing one may already be {verb}d: read them back with "
                     "get_objects or count_objects before retrying.")


# ------------------------------------------------------------------
# Tool bodies. `app` is a guard.ScopedApplication bound to one model.
# ------------------------------------------------------------------

def describe_object_type(object_type: str, search: str | None = None) -> dict[str, Any]:
    """Local: the fields of an object type's message, with types and enum values."""
    short = _short(object_type)
    cls = message_class(short)
    words = [w for w in (search or "").lower().replace("_", " ").split() if w]
    fields = []
    for f in cls.DESCRIPTOR.fields:
        if words and not all(w in f.name for w in words):
            continue
        entry: dict[str, Any] = {"name": f.name}
        if f.enum_type is not None:
            values = [v.name for v in f.enum_type.values]
            entry["type"] = "enum"
            entry["values"] = values[:MAX_ENUM_VALUES]
            if len(values) > MAX_ENUM_VALUES:
                entry["values_total"] = len(values)
        elif f.message_type is not None:
            entry["type"] = f"message {f.message_type.name}"
            entry["fields"] = [s.name for s in f.message_type.fields][:30]
        else:
            entry["type"] = SCALAR_TYPES.get(f.type, f"type {f.type}")
        if getattr(f, "is_repeated", None) is True or (not hasattr(f, "is_repeated") and f.label == f.LABEL_REPEATED):
            entry["repeated"] = True
        fields.append(entry)
    return {"object_type": short, "message": cls.__name__, "count": len(fields), "fields": fields,
            "needs_load_case": needs_parent(cls),
            "note": "Values in SI units (m, N, Pa, rad); enums by name. Result fields (length, mass...) are "
                    "computed by RFEM and ignored on create/update."}


def get_objects(app: Any, object_type: str, numbers: list[int], load_case: int | None = None,
                fields: list[str] | None = None) -> dict[str, Any]:
    """1 API request: whole objects (every field RFEM returns, unlike the tables)."""
    short = _short(object_type)
    cls = message_class(short)
    if not numbers:
        raise RfemError("Give the object numbers to read.")
    if needs_parent(cls) and not _whole(load_case):
        raise RfemError(f"{short} objects are numbered within a load case: give load_case.")
    parent = {PARENT_FIELD: int(load_case)} if needs_parent(cls) else {}
    got = app.get_object_list([cls(no=int(n), **parent) for n in numbers])
    return {"object_type": short, "count": len(got), "objects": [to_dict(m, fields) for m in got]}


def create_objects(app: Any, objects: list[dict[str, Any]]) -> dict[str, Any]:
    """1 API request. RFEM creates them in the order given."""
    parsed = _parse_all(objects)
    try:
        app.create_object_list([m for _, m in parsed])
    except Exception as e:
        raise _refused(e, "create") from e
    return _with_warnings(app, {"created": [_key(s, m) for s, m in parsed], "count": len(parsed)})


def update_objects(app: Any, objects: list[dict[str, Any]]) -> dict[str, Any]:
    """1 API request. Only the fields given change."""
    parsed = _parse_all(objects)
    changed = []
    for short, msg in parsed:
        names = [f.name for f, _ in msg.ListFields() if f.name not in ("no", PARENT_FIELD)]
        if not names:
            raise RfemError(f"{short} {msg.no}: give at least one field to change.")
        changed.append({**_key(short, msg), "fields": names})
    try:
        app.update_object_list([m for _, m in parsed])
    except Exception as e:
        raise _refused(e, "update") from e
    return _with_warnings(app, {"updated": changed, "count": len(parsed)})


def delete_objects(app: Any, objects: list[dict[str, Any]]) -> dict[str, Any]:
    """1 API request."""
    parsed = _parse_all(objects, key_only=True)
    try:
        app.delete_object_list([m for _, m in parsed])
    except Exception as e:
        raise _refused(e, "delete") from e
    return _with_warnings(app, {"deleted": [_key(s, m) for s, m in parsed], "count": len(parsed)})


def calculate_all(app: Any, skip_warnings: bool = True) -> dict[str, Any]:
    """2 API requests: calculate, then check results exist."""
    result = app.calculate_all(skip_warnings=bool(skip_warnings))
    out: dict[str, Any] = {"succeeded": bool(result.succeeded)}
    if result.message:
        out["message"] = result.message
    if result.data:
        out["data"] = result.data
    try:
        out["has_results"] = bool(app.has_results().value)
    except Exception as e:
        out["has_results_error"] = f"{type(e).__name__}: {e}"
    return _with_warnings(app, out)
