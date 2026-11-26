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


"""Names the user types -> dlubal.api enum values and ObjectIds.

Object types and result tables are protobuf enums with long names (OBJECT_TYPE_MEMBER,
STATIC_ANALYSIS_NODES_SUPPORT_FORCES_TABLE). The tools take short, case-insensitive names
("member", "static analysis nodes support forces") and suggest close matches on a typo.
Listing and resolving names is local: it does not call RFEM.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

from .errors import RfemError

OBJECT_PREFIX = "OBJECT_TYPE_"
TABLE_SUFFIX = "_TABLE"

# Loading prefixes as RFEM shows them in its navigator and tables.
LOADING_PREFIXES = {
    "LC": "OBJECT_TYPE_LOAD_CASE",
    "CO": "OBJECT_TYPE_LOAD_COMBINATION",
    "RC": "OBJECT_TYPE_RESULT_COMBINATION",
    "DS": "OBJECT_TYPE_DESIGN_SITUATION",
}

_LOADING = re.compile(r"^\s*([A-Za-z]{2})\s*(\d+)\s*$")


def _object_type_enum() -> Any:
    from dlubal.api.rfem.object_type_pb2 import ObjectType
    return ObjectType


def _result_table_enum() -> Any:
    from dlubal.api.rfem.results.result_table_pb2 import ResultTable
    return ResultTable


def _normalise(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", name.strip().upper()).strip("_")


def suggest(name: str, candidates: list[str], n: int = 3) -> str:
    close = difflib.get_close_matches(name, candidates, n=n, cutoff=0.5)
    return f" Did you mean: {', '.join(close)}?" if close else ""


def _search(names: list[str], search: str | None) -> list[str]:
    words = [w for w in _normalise(search or "").split("_") if w]
    return [n for n in names if all(w in n for w in words)]


# ------------------------------------------------------------------
# Object types
# ------------------------------------------------------------------

def object_type_names() -> list[str]:
    """Short names, e.g. 'MEMBER', without the OBJECT_TYPE_ prefix or the UNKNOWN entry."""
    names = [n[len(OBJECT_PREFIX):] for n in _object_type_enum().keys() if n.startswith(OBJECT_PREFIX)]
    return sorted(n for n in names if n != "UNKNOWN")


def object_type_name(value: int) -> str:
    full = _object_type_enum().Name(value)
    return full[len(OBJECT_PREFIX):] if full.startswith(OBJECT_PREFIX) else full


def resolve_object_type(name: str) -> int:
    """'member', 'Members', 'OBJECT_TYPE_MEMBER' -> the ObjectType value."""
    enum = _object_type_enum()
    key = _normalise(name)
    if key.startswith(OBJECT_PREFIX):
        key = key[len(OBJECT_PREFIX):]
    names = object_type_names()
    for candidate in (key, key[:-1] if key.endswith("S") else None, key[:-2] if key.endswith("ES") else None):
        if candidate and candidate in names:
            return enum.Value(OBJECT_PREFIX + candidate)
    raise RfemError(f"Unknown object type '{name}'.{suggest(key, names)} Use list_object_types to search.")


def list_object_types(search: str | None = None) -> dict[str, Any]:
    names = _search(object_type_names(), search)
    return {"search": search, "count": len(names), "object_types": [n.lower() for n in names]}


# ------------------------------------------------------------------
# Result tables
# ------------------------------------------------------------------

def result_table_names() -> list[str]:
    """Short names, e.g. 'STATIC_ANALYSIS_NODES_SUPPORT_FORCES', without the _TABLE suffix."""
    names = [n[:-len(TABLE_SUFFIX)] if n.endswith(TABLE_SUFFIX) else n for n in _result_table_enum().keys()]
    return sorted(n for n in names if "UNKNOWN" not in n)


def resolve_result_table(name: str) -> int:
    enum = _result_table_enum()
    key = _normalise(name)
    if key.endswith(TABLE_SUFFIX):
        key = key[:-len(TABLE_SUFFIX)]
    for full in (key + TABLE_SUFFIX, key):
        if full in enum.keys():
            return enum.Value(full)
    raise RfemError(f"Unknown result table '{name}'.{suggest(key, result_table_names())} "
                    "Use list_result_tables to search.")


def list_result_tables(search: str | None = None) -> dict[str, Any]:
    names = _search(result_table_names(), search)
    return {"search": search, "count": len(names), "result_tables": [n.lower() for n in names]}


# ------------------------------------------------------------------
# Loadings
# ------------------------------------------------------------------

def parse_loading(text: str) -> Any:
    """'LC1', 'CO 12', 'rc3', 'DS1' -> an ObjectId for that loading."""
    from dlubal.api.rfem.object_id_pb2 import ObjectId

    match = _LOADING.match(text or "")
    prefix = match.group(1).upper() if match else ""
    if prefix not in LOADING_PREFIXES:
        raise RfemError(f"Loading '{text}' not understood. Use a prefix and number as RFEM shows them: "
                        "LC1 (load case), CO1 (load combination), RC1 (result combination), DS1 (design situation).")
    return ObjectId(no=int(match.group(2)), object_type=_object_type_enum().Value(LOADING_PREFIXES[prefix]))


def loading_label(object_type: int, no: int) -> str:
    full = _object_type_enum().Name(object_type)
    for prefix, name in LOADING_PREFIXES.items():
        if name == full:
            return f"{prefix}{no}"
    return f"{object_type_name(object_type).lower()} {no}"
