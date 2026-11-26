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


"""Object tables and result tables: read once from RFEM, then filter, sort and cap locally.

Each read is one API request whatever the filters, so filtering happens here, not in RFEM.
Object tables are read in SI units; result tables come in the units RFEM reports per column.
"""

from __future__ import annotations

import csv
import math
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from .errors import RfemError
from .naming import parse_loading, resolve_object_type, resolve_result_table, suggest

DEFAULT_EXPORT_DIR = Path(tempfile.gettempdir()) / "rfem6-mcp"


# ------------------------------------------------------------------
# Values
# ------------------------------------------------------------------

def sig(value: Any, digits: int = 5) -> Any:
    """Round floats to `digits` significant figures for the chat; other values pass through."""
    if isinstance(value, float) and math.isfinite(value) and value != 0.0:
        return float(f"{value:.{digits}g}")
    return value


def cell(value: Any) -> Any:
    """A pandas/numpy cell -> a plain JSON value."""
    if value is None:
        return None
    if hasattr(value, "item") and not isinstance(value, (list, tuple, dict)):
        try:
            value = value.item()  # numpy scalar
        except (TypeError, ValueError):
            pass
    if isinstance(value, bool) or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        if math.isnan(value):
            return None
        return value if math.isfinite(value) else str(value)
    try:
        import pandas as pd
        if value is pd.NA or value is pd.NaT:
            return None
    except ImportError:
        pass
    if isinstance(value, (list, tuple)):
        return [cell(v) for v in value]
    return str(value)


def frame(table: Any) -> tuple[list[str], dict[str, str], dict[str, str], list[list[Any]]]:
    """A dlubal.api Table -> (column ids, units by id, names by id, rows)."""
    df = table.data
    fields = [str(c) for c in df.columns]
    units: dict[str, str] = {}
    names: dict[str, str] = {}
    for meta in getattr(table, "columns", None) or []:
        cid = str(getattr(meta, "id", "") or "")
        if not cid:
            continue
        if getattr(meta, "unit", ""):
            units[cid] = meta.unit
        if getattr(meta, "name", ""):
            names[cid] = meta.name
    rows = [[cell(v) for v in r] for r in df.itertuples(index=False, name=None)]
    return fields, units, names, rows


# ------------------------------------------------------------------
# Shaping
# ------------------------------------------------------------------

def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _matches(value: Any, wanted: list[Any]) -> bool:
    text = "" if value is None else str(value).strip().lower()
    number = _number(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    for w in wanted:
        if number is not None and _number(w) is not None:
            if math.isclose(number, _number(w), rel_tol=1e-9, abs_tol=1e-12):
                return True
        elif text == str(w).strip().lower():
            return True
    return False


def _column(fields: list[str], col: str, arg: str) -> int:
    if col not in fields:
        raise RfemError(f"{arg}: column '{col}' not in table.{suggest(col, fields)}")
    return fields.index(col)


def filter_rows(fields: list[str], rows: list[list[Any]], where: dict[str, Any] | None) -> list[list[Any]]:
    if not where:
        return rows
    conditions = [(_column(fields, col, "where"), wanted if isinstance(wanted, list) else [wanted])
                  for col, wanted in where.items()]
    return [r for r in rows if all(_matches(r[i], w) for i, w in conditions)]


def sort_rows(fields: list[str], rows: list[list[Any]], sort_by: str | None, descending: bool,
              by_abs: bool) -> list[list[Any]]:
    if not sort_by:
        return rows
    i = _column(fields, sort_by, "sort_by")
    numeric = [r for r in rows if isinstance(r[i], (int, float)) and not isinstance(r[i], bool)]
    other = [r for r in rows if not (isinstance(r[i], (int, float)) and not isinstance(r[i], bool))]
    numeric.sort(key=lambda r: abs(r[i]) if by_abs else r[i], reverse=descending)
    return numeric + other


def project(fields: list[str], rows: list[list[Any]], columns: list[str] | None) -> tuple[list[str], list[list[Any]]]:
    if not columns:
        return fields, rows
    idx = [_column(fields, c, "columns") for c in columns]
    return list(columns), [[r[i] for i in idx] for r in rows]


def stats(fields: list[str], rows: list[list[Any]]) -> dict[str, dict[str, Any]]:
    out = {}
    for i, f in enumerate(fields):
        present = [r[i] for r in rows if r[i] is not None]
        values = [v for v in present if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if values and len(values) == len(present) and f != "no":
            out[f] = {"min": sig(float(min(values))), "max": sig(float(max(values)))}
    return out


# ------------------------------------------------------------------
# Reading
# ------------------------------------------------------------------

def _read(app: Any, kind: str, name: str, loading: str | None) -> tuple[Any, dict[str, Any]]:
    """One API request. Returns the dlubal Table and what was read."""
    if kind == "object":
        object_type = resolve_object_type(name)
        loading_id = parse_loading(loading) if loading else None
        table = app.get_object_table(object_type, use_current_units=False, loading=loading_id)
        return table, {"object_type": name, "units_system": "SI (m, N, Pa, kg, rad)"}
    if kind == "result":
        if not loading:
            raise RfemError("Result tables need a loading, e.g. loading='LC1' or 'CO3'. Use list_loadings to see them.")
        table = app.get_result_table(resolve_result_table(name), parse_loading(loading))
        return table, {"result_table": name, "loading": loading.strip().upper().replace(" ", "")}
    raise RfemError(f"kind must be 'object' or 'result', not '{kind}'.")


def _query(app: Any, kind: str, name: str, loading: str | None, columns: list[str] | None,
           where: dict[str, Any] | None, sort_by: str | None, descending: bool, by_abs: bool) -> dict[str, Any]:
    start = time.perf_counter()
    table, header = _read(app, kind, name, loading)
    elapsed = time.perf_counter() - start
    fields, units, names, rows = frame(table)
    matched = sort_rows(fields, filter_rows(fields, rows, where), sort_by, descending, by_abs)
    out_fields, out_rows = project(fields, matched, columns)
    result: dict[str, Any] = dict(header)
    result.update({
        "rows_in_table": len(rows),
        "rows_matched": len(matched),
        "columns": out_fields,
        "units": {c: units[c] for c in out_fields if c in units},
        "column_names": {c: names[c] for c in out_fields if c in names and names[c] != c},
        "_rows": out_rows,  # full precision; get_* rounds for the chat, export does not
        "stats": stats(out_fields, out_rows),
        "read_seconds": round(elapsed, 2),
    })
    warning = getattr(table, "warning", "")
    if warning:
        result["rfem_warning"] = str(warning).strip()
    return result


def _cap(result: dict[str, Any], max_rows: int, empty_hint: str) -> dict[str, Any]:
    rows = result.pop("_rows")
    shown = rows[:max_rows] if max_rows >= 0 else rows
    result["rows_returned"] = len(shown)
    result["rows"] = [[sig(v) for v in r] for r in shown]
    if len(shown) < len(rows):
        result["truncated"] = True
        result["hint"] = ("More rows matched than returned. Narrow with where/columns/sort_by, raise max_rows, "
                          "or use export_table to write every matched row to CSV.")
    if result["rows_in_table"] == 0:
        result["hint"] = empty_hint
    return result


def get_object_table(app: Any, object_type: str, columns: list[str] | None = None,
                     where: dict[str, Any] | None = None, sort_by: str | None = None, descending: bool = True,
                     by_abs: bool = False, max_rows: int = 50, loading: str | None = None) -> dict[str, Any]:
    result = _query(app, "object", object_type, loading, columns, where, sort_by, descending, by_abs)
    return _cap(result, max_rows, "The model has no objects of this type.")


def get_result_table(app: Any, table: str, loading: str, columns: list[str] | None = None,
                     where: dict[str, Any] | None = None, sort_by: str | None = None, descending: bool = True,
                     by_abs: bool = False, max_rows: int = 50) -> dict[str, Any]:
    result = _query(app, "result", table, loading, columns, where, sort_by, descending, by_abs)
    return _cap(result, max_rows, "The table is empty for this loading. Check the loading has been calculated "
                                  "(model_info shows has_results) and that the model has objects of this kind.")


# ------------------------------------------------------------------
# Export
# ------------------------------------------------------------------

def _default_export_path(name: str, loading: str | None) -> Path:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", f"{name}_{loading or ''}").strip("_")
    return DEFAULT_EXPORT_DIR / f"{slug}__{time.strftime('%Y%m%d-%H%M%S')}.csv"


def export_table(app: Any, kind: str, name: str, loading: str | None = None, path: str | None = None,
                 columns: list[str] | None = None, where: dict[str, Any] | None = None, sort_by: str | None = None,
                 descending: bool = True, by_abs: bool = False, overwrite: bool = False) -> dict[str, Any]:
    if path:
        target = Path(path).expanduser()
        if target.suffix.lower() != ".csv":
            raise RfemError("export path must end in .csv")
        if not target.parent.is_dir():
            raise RfemError(f"Folder does not exist: {target.parent}")
    else:
        target = _default_export_path(name, loading)
        target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not overwrite:
        raise RfemError(f"{target} already exists. Pass overwrite=true or choose another path.")

    result = _query(app, kind, name, loading, columns, where, sort_by, descending, by_abs)
    rows = result.pop("_rows")
    units = result["units"]
    header = [f"{c} [{units[c]}]" if c in units else c for c in result["columns"]]
    with target.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)

    result["path"] = str(target)
    result["rows_written"] = len(rows)
    result["csv_header"] = header
    result["preview"] = [[sig(v) for v in r] for r in rows[:3]]
    return result
