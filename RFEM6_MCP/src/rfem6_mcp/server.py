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


"""MCP server (stdio) for the models open in RFEM 6 on this machine: read any, write to a named one."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import models, naming, queries, tables
from . import objects as objs
from .connection import Connection, Worker
from .errors import RfemError, RfemNotAvailableError, describe_grpc_failure
from .guard import ReadOnlyApplication, ScopedApplication

INSTRUCTIONS = (
    "Read and edit the models open in Dlubal RFEM 6 on this machine, through the Dlubal gRPC API. "
    "Reading: find names with list_object_types / list_result_tables / describe_object_type (local, free), then "
    "read with get_object_table (one table, filtered, sorted, capped), get_objects (whole objects with every "
    "field), get_result_table (one result table for one loading such as LC1 or CO3) or export_table (CSV). "
    "Read tools take an optional model; without it they read the active model (the RFEM window in front, "
    "which can change between calls). "
    "Writing: every write tool takes a required model (guid or name, from list_models) and acts on that model "
    "only, never on whichever window is active. Model tools: list_models, create_model, open_model, "
    "save_model, close_model, set_active_model. Object tools: create_objects, update_objects (only the fields "
    "given change), delete_objects, calculate_all. Objects are dicts {object_type, no, ...fields} in SI units "
    "(m, N, Pa, rad) with enums by name; loads also need load_case; describe_object_type lists the fields. "
    "Create objects in dependency order (materials, sections, nodes, lines, members, supports, load cases, "
    "loads): RFEM applies a list in order and does not roll back on failure. Models listed in the "
    "RFEM_MCP_PROTECTED_MODELS environment variable are refused for writes. Nothing here can be undone: "
    "confirm with the user before changing, calculating, saving or closing a model they did not ask you to "
    "change. RFEM serves one API client at a time; the server connects only for each call. Every RFEM call "
    "counts against the user's Dlubal API request quota (model_info shows it), so prefer one table read with "
    "where/columns/sort_by over many small calls. Results exist only after the model is calculated."
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
LOCAL = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
ADDITIVE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
CHANGES = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False,
                              open_world_hint=False)

server = MCPServer("rfem6", instructions=INSTRUCTIONS, log_level="WARNING")
_worker = Worker()
_connection = Connection()

Where = dict[str, str | float | list[str | float]] | None


def to_json(data: Any) -> str:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def _grpc_code(e: Exception) -> str | None:
    code = getattr(e, "code", None)
    if not callable(code):
        return None
    try:
        return code().name
    except Exception:
        return None


def _guarded(raw: Any, model: str | None, write: bool, new_models: bool, protect: bool) -> ScopedApplication:
    """Resolve `model` to a guid (1 API request) and bind the guard to it; no model reads the active model."""
    if model is None or not str(model).strip():
        if write:
            raise RfemError("This tool changes a model: name it in the model argument (guid or name, from "
                            "list_models). It never acts on whichever RFEM window is active.")
        return ScopedApplication(raw, new_models=new_models)
    ref = models.resolve(ReadOnlyApplication(raw), str(model), for_write=write and protect)
    return ScopedApplication(raw, guid=ref.guid, write=write, new_models=new_models, model=ref)


def run_query(query: Callable[..., dict[str, Any]], *args: Any, model: str | None = None, write: bool = False,
              new_models: bool = False, protect: bool = True) -> dict[str, Any]:
    """Run on the worker thread: connect, bind the guard to the model, run the query, release the connection
    (RFEM serves one API client at a time). A client/RFEM version mismatch is added as "warning"."""
    try:
        with _connection.session() as raw:
            app = _guarded(raw, model, write, new_models, protect)
            result = query(app, *args)
        if isinstance(result, dict):
            if app.model is not None and "model" not in result:
                result = {"model": app.model.as_dict(), **result}
            if _connection.version_warning:
                result = {"warning": _connection.version_warning, **result}
        return result
    except RfemNotAvailableError:
        _connection.reset()
        raise
    except RfemError:
        raise
    except Exception as e:
        code = _grpc_code(e)
        details = getattr(e, "details", None)
        detail = details() if callable(details) else str(e)
        known = describe_grpc_failure(code or str(e), detail or str(e))
        if known:
            _connection.reset()
            raise RfemError(known) from e
        if code == "UNAVAILABLE":
            _connection.reset()
            raise RfemNotAvailableError(f"RFEM is not reachable (closed, or its API server stopped). {detail}") from e
        if code in {"UNAUTHENTICATED", "PERMISSION_DENIED"}:
            _connection.reset()
            raise RfemError(f"RFEM refused the API key ({code}). Check %LocalAppData%\\Dlubal\\api\\config.ini "
                            f"and the API subscription. {detail}") from e
        if code:
            raise RfemError(f"RFEM API call failed ({code}): {detail}") from e
        raise RfemError(f"RFEM API call failed: {type(e).__name__}: {e}") from e


async def call(query: Callable[..., dict[str, Any]], *args: Any, **options: Any) -> str:
    try:
        result = await asyncio.wrap_future(_worker.submit(lambda: run_query(query, *args, **options)))
    except RfemError as e:
        raise ToolError(str(e)) from e
    return to_json(result)


def local(fn: Callable[..., dict[str, Any]], *args: Any) -> str:
    try:
        return to_json(fn(*args))
    except RfemError as e:
        raise ToolError(str(e)) from e


# ==================================================================
# Read
# ==================================================================

@server.tool(annotations=READ_ONLY, structured_output=False)
async def model_info(model: str | None = None) -> str:
    """RFEM version, the model (name, path, project; the active model unless `model` names one), open models,
    whether results exist, and the Dlubal API subscription with requests used and the limit. Costs 5 API
    requests (+1 with model)."""
    return await call(queries.model_info, model=model)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def count_objects(object_types: list[str] | None = None, model: str | None = None) -> str:
    """Count the objects in a model by type (nodes, lines, members, surfaces, materials, sections,
    load cases...). object_types: optional short names to count only those, e.g. ["member", "surface"].
    model: guid or name; default the active model. Costs 1 API request (+1 with model)."""
    return await call(queries.count_objects, object_types, model=model)


@server.tool(annotations=LOCAL, structured_output=False)
async def list_object_types(search: str | None = None) -> str:
    """Object type names accepted by get_object_table, get_objects and the write tools, e.g. node, line,
    member, surface, material, cross_section, thickness, nodal_support, load_case, nodal_load, member_load.
    search: words that must all appear, e.g. "support" or "member set". Local: no API request."""
    return local(naming.list_object_types, search)


@server.tool(annotations=LOCAL, structured_output=False)
async def describe_object_type(object_type: str, search: str | None = None) -> str:
    """The fields of one object type as get_objects returns them and create_objects / update_objects take
    them: names, types (double, int, bool, string, enum with its values, nested message), repeated, and
    whether it needs load_case. search: words that must all appear in the field name, e.g. "coordinate" or
    "rotation". Local: no API request."""
    return local(objs.describe_object_type, object_type, search)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def get_object_table(
    object_type: str,
    columns: list[str] | None = None,
    where: Where = None,
    sort_by: str | None = None,
    descending: bool = True,
    by_abs: bool = False,
    max_rows: int = 50,
    model: str | None = None,
) -> str:
    """Read the table of one object type from a model (as in the RFEM tables), in SI units.

    object_type: a name from list_object_types, e.g. "member", "node", "material", "cross_section".
    columns: return only these column ids. Ids come from RFEM and differ by table (the member table's
      number column is "member_no", not "no"): read once without columns to see them.
    where: exact-match filters, e.g. {"member_no": [1, 2, 3]} or {"type": "TYPE_BEAM"}.
    sort_by / descending / by_abs: sort before capping.
    max_rows: rows returned (stats cover all matched rows). Column ids, names and units are in the response.
    model: guid or name; default the active model.
    Costs 1 API request (+1 with model); read once and filter here rather than calling per object.
    """
    return await call(tables.get_object_table, object_type, columns, where, sort_by, descending, by_abs, max_rows,
                      model=model)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def get_objects(
    object_type: str,
    numbers: list[int],
    model: str | None = None,
    load_case: int | None = None,
    fields: list[str] | None = None,
) -> str:
    """Read whole objects by number, with every field RFEM returns (more than the tables show, e.g. a
    member's rotation_help_node). Field names match create_objects / update_objects.
    load_case: needed for loads. fields: return only these fields (plus no). model: guid or name; default
    the active model. Costs 1 API request (+1 with model)."""
    return await call(objs.get_objects, object_type, numbers, load_case, fields, model=model)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def list_loadings(limit: int = 200, model: str | None = None) -> str:
    """Load cases, load combinations, design situations and result combinations of a model, with numbers,
    names and types. Each group lists at most `limit` items. model: guid or name; default the active model.
    Costs 4 API requests (+1 with model)."""
    return await call(queries.list_loadings, limit, model=model)


@server.tool(annotations=LOCAL, structured_output=False)
async def list_result_tables(search: str | None = None) -> str:
    """Result table names accepted by get_result_table (as in the RFEM result tables), e.g.
    static_analysis_nodes_support_forces, static_analysis_members_internal_forces,
    static_analysis_nodes_global_deformations, static_analysis_summary, modal_analysis_natural_frequencies.
    search: words that must all appear, e.g. "static members internal forces". Local: no API request."""
    return local(naming.list_result_tables, search)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def get_result_table(
    table: str,
    loading: str,
    columns: list[str] | None = None,
    where: Where = None,
    sort_by: str | None = None,
    descending: bool = True,
    by_abs: bool = False,
    max_rows: int = 50,
    model: str | None = None,
) -> str:
    """Read one RFEM result table for one loading, if the model has been calculated.

    table: a name from list_result_tables. loading: LC<no>, CO<no>, RC<no> or DS<no>, e.g. "CO3".
    columns / where / sort_by / descending / by_abs / max_rows: as in get_object_table, e.g.
    sort_by="m_y", by_abs=true for the largest bending moments. Units per column are in the response.
    model: guid or name; default the active model. Costs 1 API request (+1 with model).
    """
    return await call(tables.get_result_table, table, loading, columns, where, sort_by, descending, by_abs, max_rows,
                      model=model)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def export_table(
    kind: str,
    name: str,
    loading: str | None = None,
    path: str | None = None,
    columns: list[str] | None = None,
    where: Where = None,
    sort_by: str | None = None,
    descending: bool = True,
    by_abs: bool = False,
    overwrite: bool = False,
    model: str | None = None,
) -> str:
    """Write every matched row of an object table (kind="object") or result table (kind="result") to CSV
    and return a summary plus the path. name: the object type or result table. loading: needed for results.
    path: a .csv path in an existing folder; defaults to %TEMP%/rfem6-mcp/<name>_<loading>__<timestamp>.csv.
    The header carries units, e.g. "n [N]". Only writes the CSV; never touches the model.
    model: guid or name; default the active model. Costs 1 API request (+1 with model).
    """
    return await call(tables.export_table, kind, name, loading, path, columns, where, sort_by, descending, by_abs,
                      overwrite, model=model)


# ==================================================================
# Models
# ==================================================================

@server.tool(annotations=READ_ONLY, structured_output=False)
async def list_models() -> str:
    """The models open in RFEM: name, guid, path (empty until saved), which one is active and which are
    protected from writes (RFEM_MCP_PROTECTED_MODELS). Costs 2 API requests."""
    return await call(models.list_models)


@server.tool(annotations=ADDITIVE, structured_output=False)
async def create_model(name: str, template_path: str | None = None) -> str:
    """Create a new, empty, unsaved model in RFEM (from an .rf6 template if template_path is given) and
    return its guid. Name it by that guid in later calls (names can repeat). RFEM brings the new model's
    window to the front. Costs 2 API requests."""
    return await call(models.create_model, name, template_path, new_models=True)


@server.tool(annotations=ADDITIVE, structured_output=False)
async def open_model(path: str) -> str:
    """Open an .rf6 file in RFEM and return its name and guid. Costs 2 API requests."""
    return await call(models.open_model, path, new_models=True)


@server.tool(annotations=CHANGES, structured_output=False)
async def save_model(model: str, path: str | None = None, results: bool | None = None,
                     fe_mesh: bool | None = None) -> str:
    """Save one model. model: guid or name (required). path: an .rf6 path in an existing folder to save
    to (Save As; RFEM overwrites a file already there); without it the model is saved to its own file, and a
    never-saved model needs a path. results / fe_mesh: save results / the FE mesh with it (RFEM default
    if omitted). Costs 3 API requests."""
    return await call(models.save_model, path, results, fe_mesh, model=model, write=True)


@server.tool(annotations=DESTRUCTIVE, structured_output=False)
async def close_model(model: str, save_changes: bool) -> str:
    """Close one model in RFEM. model: guid or name (required). save_changes: true saves it to its own file
    first; false discards unsaved changes. Costs 2 API requests."""
    return await call(models.close_model, save_changes, model=model, write=True)


@server.tool(annotations=CHANGES, structured_output=False)
async def set_active_model(model: str) -> str:
    """Bring one model's window to the front in RFEM (the model read tools use when given no model).
    RFEM may put another window in front at the next API connection, so name the model in later calls
    instead of relying on this. Changes nothing in the model. Costs 3 API requests."""
    return await call(models.set_active_model, model=model, write=True, protect=False)


# ==================================================================
# Objects
# ==================================================================

@server.tool(annotations=ADDITIVE, structured_output=False)
async def create_objects(model: str, objects: list[dict[str, Any]]) -> str:
    """Create objects in one model. model: guid or name (required).

    objects: dicts {"object_type": ..., "no": ..., <fields>} in SI units, enums by name, created in the order
    given (dependencies first), e.g.
      {"object_type": "material", "no": 1, "name": "S355"}
      {"object_type": "cross_section", "no": 1, "material": 1, "name": "IPE 300"}
      {"object_type": "node", "no": 1, "coordinate_1": 0, "coordinate_2": 0, "coordinate_3": 0}
      {"object_type": "line", "no": 1, "definition_nodes": [1, 2]}
      {"object_type": "member", "no": 1, "line": 1, "type": "TYPE_BEAM", "cross_section_start": 1}
      {"object_type": "nodal_support", "no": 1, "nodes": [1], "spring_x": 1e30, "spring_y": 1e30, ...}
      {"object_type": "load_case", "no": 1, "name": "Live", "static_analysis_settings": 1}
      {"object_type": "nodal_load", "no": 1, "load_case": 1, "nodes": [2], "load_type": "LOAD_TYPE_FORCE",
       "load_direction": "LOAD_DIRECTION_GLOBAL_Z_OR_USER_DEFINED_W_TRUE_LENGTH", "force_magnitude": 10000}
    describe_object_type lists every field. Not atomic: on failure, objects before the failing one may exist.
    Costs 2 API requests."""
    return await call(objs.create_objects, objects, model=model, write=True)


@server.tool(annotations=CHANGES, structured_output=False)
async def update_objects(model: str, objects: list[dict[str, Any]]) -> str:
    """Change fields of existing objects in one model. model: guid or name (required).
    objects: dicts {"object_type", "no", ("load_case" for loads), <fields to change>}; fields not given keep
    their values, e.g. {"object_type": "node", "no": 2, "coordinate_1": 6.0}. Not atomic.
    Costs 2 API requests."""
    return await call(objs.update_objects, objects, model=model, write=True)


@server.tool(annotations=DESTRUCTIVE, structured_output=False)
async def delete_objects(model: str, objects: list[dict[str, Any]]) -> str:
    """Delete objects from one model. model: guid or name (required).
    objects: dicts {"object_type", "no"} (plus "load_case" for loads). Not atomic. Costs 2 API requests."""
    return await call(objs.delete_objects, objects, model=model, write=True)


@server.tool(annotations=CHANGES, structured_output=False)
async def calculate_all(model: str, skip_warnings: bool = True) -> str:
    """Run every analysis of one model (all load cases and combinations to solve). model: guid or name
    (required). skip_warnings: continue past calculation warnings. Can take a long time on big models.
    Returns success, RFEM's message and whether results exist. Costs 3 API requests."""
    return await call(objs.calculate_all, skip_warnings, model=model, write=True)


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    server.run("stdio")


if __name__ == "__main__":
    main()
