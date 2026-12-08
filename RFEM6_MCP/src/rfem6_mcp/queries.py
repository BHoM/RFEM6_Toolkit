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


"""Summary queries: model and application info, object counts, loadings."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .connection import client_version
from .naming import object_type_name, resolve_object_type
from .tables import frame, sig

# Object tables read by list_loadings, and the columns worth showing from each.
LOADING_TABLES = ("load_case", "load_combination", "design_situation", "result_combination")
LOADING_COLUMNS = ("no", "name", "analysis_type", "action_category", "design_situation", "design_situation_type",
                   "combination_wizard", "to_solve", "calculate_critical_load", "static_analysis_settings")


def _message(msg: Any) -> dict[str, Any]:
    from google.protobuf.json_format import MessageToDict
    return MessageToDict(msg, preserving_proto_field_name=True)


def _try(fn: Any) -> tuple[Any, str | None]:
    try:
        return fn(), None
    except Exception as e:  # one missing piece should not hide the rest
        return None, f"{type(e).__name__}: {e}"


def model_info(app: Any) -> dict[str, Any]:
    """5 API requests: application, active model, open models, results, subscription."""
    out: dict[str, Any] = {}
    errors: dict[str, str] = {}

    info, err = _try(app.get_application_info)
    if info is not None:
        out["application"] = {"name": info.name, "version": info.version, "full_version": info.full_version,
                              "language": info.language_name, "dlubal_api_client": client_version()}
    elif err:
        errors["application"] = err

    main, err = _try(app.get_model_main_parameters)
    if main is not None:
        out["model"] = {k: v for k, v in _message(main).items() if v}
    elif err:
        errors["model"] = err

    models, err = _try(app.get_model_list)
    if models is not None:
        out["open_models"] = [_message(m) for m in models.model_info]
    elif err:
        errors["open_models"] = err

    has, err = _try(app.has_results)
    if has is not None:
        out["has_results"] = bool(getattr(has, "value", has))
    elif err:
        errors["has_results"] = err

    sub, err = _try(app.get_subscription_info)
    if sub is not None:
        out["api_subscription"] = {"plan": sub.subscription_plan, "requests_used": sub.api_requests_count,
                                   "requests_limit": sub.api_requests_limit}
    elif err:
        errors["api_subscription"] = err

    if errors:
        out["errors"] = errors
    return out


def count_objects(app: Any, object_types: list[str] | None = None) -> dict[str, Any]:
    """1 API request: every object id in the model, counted by type."""
    ids = app.get_object_id_list()
    counts: Counter[str] = Counter()
    unknown: Counter[int] = Counter()
    for i in ids.object_id:
        try:
            counts[object_type_name(i.object_type).lower()] += 1
        except ValueError:  # a type this dlubal.api client does not know (client older or newer than RFEM)
            unknown[int(i.object_type)] += 1
    if object_types:
        wanted = [object_type_name(resolve_object_type(t)).lower() for t in object_types]
        counts = Counter({t: counts.get(t, 0) for t in wanted})
        unknown.clear()
    ordered = dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    out: dict[str, Any] = {"total": sum(ordered.values()), "counts": ordered}
    if unknown:
        out["unknown_object_types"] = {str(k): v for k, v in sorted(unknown.items())}
        out["unknown_note"] = ("ObjectType values the installed dlubal.api client has no name for, with their counts; "
                               "not in total. The client and RFEM versions probably differ.")
    return out


def list_loadings(app: Any, limit: int = 200) -> dict[str, Any]:
    """4 API requests: load cases, load combinations, design situations, result combinations."""
    out: dict[str, Any] = {}
    for name in LOADING_TABLES:
        table, err = _try(lambda n=name: app.get_object_table(resolve_object_type(n), use_current_units=False))
        if table is None:
            out[name] = {"error": err}
            continue
        fields, _, _, rows = frame(table)
        keep = [c for c in LOADING_COLUMNS if c in fields] or fields[:6]
        idx = [fields.index(c) for c in keep]
        items = [{c: sig(r[i]) for c, i in zip(keep, idx) if r[i] not in (None, "")} for r in rows]
        group: dict[str, Any] = {"count": len(rows), "items": items[:limit]}
        if len(rows) > limit:
            group["truncated"] = True
        out[name] = group
    out["loading_ids"] = "Pass loadings to get_result_table as LC<no>, CO<no>, RC<no> or DS<no>."
    return out
