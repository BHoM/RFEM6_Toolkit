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


"""MCP server (stdio) for the RFEM 6 model open on this machine. Read-only."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import naming, queries, tables
from .connection import Connection, Worker
from .errors import RfemError, RfemNotAvailableError, describe_grpc_failure

INSTRUCTIONS = (
    "Access to the model open in Dlubal RFEM 6 on this machine (the active model), through the Dlubal gRPC API. "
    "Find the data with list_object_types / list_result_tables (local, free), then read it with get_object_table "
    "(nodes, members, surfaces, materials, sections, thicknesses, supports, load cases...) or get_result_table "
    "(one result table for one loading such as LC1 or CO3), filtered, sorted and capped; export_table writes all "
    "matched rows to CSV. Object tables are in SI units (m, N, Pa); result tables state units per column. "
    "Every RFEM read counts against the user's Dlubal API request quota (model_info shows it), so prefer one "
    "table read with where/columns/sort_by over many small calls. "
    "The server is read-only: it never creates, edits, deletes, calculates, saves or closes anything. "
    "Results only exist if the user has calculated the model in RFEM."
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
LOCAL = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

server = MCPServer("rfem6", instructions=INSTRUCTIONS, log_level="WARNING")
_worker = Worker()
_connection = Connection()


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


def run_query(query: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
    """Run on the worker thread: connect, run the query on the read-only app, release the connection
    (RFEM serves one API client at a time). A client/RFEM version mismatch is added as "warning"."""
    try:
        with _connection.session() as app:
            result = query(app, *args)
        if _connection.version_warning and isinstance(result, dict):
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


async def call(query: Callable[..., dict[str, Any]], *args: Any) -> str:
    try:
        result = await asyncio.wrap_future(_worker.submit(lambda: run_query(query, *args)))
    except RfemError as e:
        raise ToolError(str(e)) from e
    return to_json(result)


def local(fn: Callable[..., dict[str, Any]], *args: Any) -> str:
    try:
        return to_json(fn(*args))
    except RfemError as e:
        raise ToolError(str(e)) from e


@server.tool(annotations=READ_ONLY, structured_output=False)
async def model_info() -> str:
    """RFEM version, active model (name, path, project), open models, whether results exist, and the
    Dlubal API subscription with requests used and the limit. Costs 5 API requests."""
    return await call(queries.model_info)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def count_objects(object_types: list[str] | None = None) -> str:
    """Count the objects in the active model by type (nodes, lines, members, surfaces, materials, sections,
    load cases...). object_types: optional short names to count only those, e.g. ["member", "surface"].
    Costs 1 API request."""
    return await call(queries.count_objects, object_types)


@server.tool(annotations=LOCAL, structured_output=False)
async def list_object_types(search: str | None = None) -> str:
    """Object type names accepted by get_object_table, e.g. node, line, member, surface, material,
    cross_section, thickness, nodal_support, load_case, load_combination. search: words that must all
    appear, e.g. "support" or "member set". Local: no API request."""
    return local(naming.list_object_types, search)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def get_object_table(
    object_type: str,
    columns: list[str] | None = None,
    where: dict[str, str | float | list[str | float]] | None = None,
    sort_by: str | None = None,
    descending: bool = True,
    by_abs: bool = False,
    max_rows: int = 50,
) -> str:
    """Read the table of one object type from the active model (as in the RFEM tables), in SI units.

    object_type: a name from list_object_types, e.g. "member", "node", "material", "cross_section".
    columns: return only these column ids. where: exact-match filters, e.g. {"no": [1, 2, 3]} or
      {"type": "TYPE_BEAM"}. sort_by / descending / by_abs: sort before capping.
    max_rows: rows returned (stats cover all matched rows). Column ids, names and units are in the response.
    Costs 1 API request; read once and filter here rather than calling per object.
    """
    return await call(tables.get_object_table, object_type, columns, where, sort_by, descending, by_abs, max_rows)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def list_loadings(limit: int = 200) -> str:
    """Load cases, load combinations, design situations and result combinations of the active model,
    with numbers, names and types. Each group lists at most `limit` items. Costs 4 API requests."""
    return await call(queries.list_loadings, limit)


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
    where: dict[str, str | float | list[str | float]] | None = None,
    sort_by: str | None = None,
    descending: bool = True,
    by_abs: bool = False,
    max_rows: int = 50,
) -> str:
    """Read one RFEM result table for one loading, if the model has been calculated.

    table: a name from list_result_tables. loading: LC<no>, CO<no>, RC<no> or DS<no>, e.g. "CO3".
    columns / where / sort_by / descending / by_abs / max_rows: as in get_object_table, e.g.
    sort_by="m_y", by_abs=true for the largest bending moments. Units per column are in the response.
    Costs 1 API request.
    """
    return await call(tables.get_result_table, table, loading, columns, where, sort_by, descending, by_abs, max_rows)


@server.tool(annotations=READ_ONLY, structured_output=False)
async def export_table(
    kind: str,
    name: str,
    loading: str | None = None,
    path: str | None = None,
    columns: list[str] | None = None,
    where: dict[str, str | float | list[str | float]] | None = None,
    sort_by: str | None = None,
    descending: bool = True,
    by_abs: bool = False,
    overwrite: bool = False,
) -> str:
    """Write every matched row of an object table (kind="object") or result table (kind="result") to CSV
    and return a summary plus the path. name: the object type or result table. loading: needed for results.
    path: a .csv path in an existing folder; defaults to %TEMP%/rfem6-mcp/<name>_<loading>__<timestamp>.csv.
    The header carries units, e.g. "n [N]". Only writes the CSV; never touches the model. Costs 1 API request.
    """
    return await call(tables.export_table, kind, name, loading, path, columns, where, sort_by, descending, by_abs,
                      overwrite)


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    server.run("stdio")


if __name__ == "__main__":
    main()
