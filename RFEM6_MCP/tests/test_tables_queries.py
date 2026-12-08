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


import csv
from types import SimpleNamespace

import pytest
from dlubal.api.rfem.object_type_pb2 import ObjectType
from dlubal.api.rfem.results.result_table_pb2 import ResultTable

from rfem6_mcp import queries, tables
from rfem6_mcp.connection import Connection
from rfem6_mcp.errors import RfemError, RfemNotAvailableError
from rfem6_mcp.guard import ReadOnlyApplication

from fakes import FakeApp


def app(**kw):
    fake = FakeApp(**kw)
    return fake, ReadOnlyApplication(fake)


# ---- object tables ----

def test_object_table_units_and_names():
    fake, ro = app()
    out = tables.get_object_table(ro, "members")
    assert out["rows_in_table"] == 3
    assert out["columns"] == ["no", "type", "length", "cross_section_start"]
    assert out["units"] == {"length": "m"}
    assert out["column_names"]["length"] == "Length"
    assert out["rows"][0] == [1, "TYPE_BEAM", 4.0, 1]
    assert isinstance(out["rows"][0][0], int)  # numpy ints become plain ints
    assert out["stats"] == {"length": {"min": 4.0, "max": 6.0}, "cross_section_start": {"min": 1.0, "max": 2.0}}
    assert fake.calls == [("get_object_table", (ObjectType.OBJECT_TYPE_MEMBER, None))]


def test_object_table_where_sort_project_cap():
    _, ro = app()
    out = tables.get_object_table(ro, "member", columns=["no", "length"], where={"type": "type_beam"},
                                  sort_by="length", max_rows=1)
    assert out["rows_matched"] == 2
    assert out["rows"] == [[2, 6.0]]  # longest beam first
    assert out["truncated"] is True


def test_where_numbers_match_across_int_and_float():
    _, ro = app()
    assert tables.get_object_table(ro, "member", where={"no": [1.0, "3"]})["rows_matched"] == 2
    assert tables.get_object_table(ro, "member", where={"length": 5})["rows_matched"] == 1


def test_unknown_column_suggests():
    _, ro = app()
    with pytest.raises(RfemError, match="Did you mean: length"):
        tables.get_object_table(ro, "member", sort_by="lenght")


def test_empty_object_table_hint():
    _, ro = app()
    out = tables.get_object_table(ro, "solid")
    assert out["rows_in_table"] == 0 and "no objects" in out["hint"]


# ---- result tables ----

def test_result_table_largest_moment():
    fake, ro = app()
    out = tables.get_result_table(ro, "static analysis members internal forces", "co 1",
                                  sort_by="m_y", by_abs=True, max_rows=2)
    # |My|: 88.12 (member 2), 42.25 (member 1 at x=4), 15.5, 0
    assert out["loading"] == "CO1"
    assert [r[0] for r in out["rows"]] == [2, 1]
    assert out["rows"][0][3] == 88.123  # 5 significant figures in the chat
    assert out["units"] == {"location_x": "m", "n": "kN", "m_y": "kNm"}
    name, (table, loading) = fake.calls[0]
    assert table == ResultTable.STATIC_ANALYSIS_MEMBERS_INTERNAL_FORCES_TABLE
    assert (loading.no, loading.object_type) == (1, ObjectType.OBJECT_TYPE_LOAD_COMBINATION)


def test_result_table_needs_loading():
    _, ro = app()
    with pytest.raises(RfemError, match="loading"):
        tables.export_table(ro, "result", "static_analysis_members_internal_forces")


# ---- export ----

def test_export_full_precision_with_units(tmp_path):
    _, ro = app()
    target = tmp_path / "forces.csv"
    out = tables.export_table(ro, "result", "static_analysis_members_internal_forces", "CO1", path=str(target),
                              where={"member_no": [1, 2]})
    assert out["rows_written"] == 3
    with target.open(encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == ["member_no", "location_x [m]", "n [kN]", "m_y [kNm]"]
    assert rows[3] == ["2", "0.0", "30.0", "88.123456"]
    with pytest.raises(RfemError, match="already exists"):
        tables.export_table(ro, "result", "static_analysis_members_internal_forces", "CO1", path=str(target))


def test_export_rejects_bad_paths(tmp_path):
    _, ro = app()
    with pytest.raises(RfemError, match=".csv"):
        tables.export_table(ro, "object", "member", path=str(tmp_path / "x.txt"))
    with pytest.raises(RfemError, match="Folder does not exist"):
        tables.export_table(ro, "object", "member", path=str(tmp_path / "missing" / "x.csv"))


# ---- summaries ----

def test_count_objects_one_request():
    fake, ro = app()
    assert queries.count_objects(ro) == {"total": 7, "counts": {"node": 4, "member": 3}}
    assert queries.count_objects(ro, ["members", "surface"])["counts"] == {"member": 3, "surface": 0}
    assert [c[0] for c in fake.calls] == ["get_object_id_list", "get_object_id_list"]


def test_model_info_keeps_going_when_one_part_fails():
    _, ro = app(fail={"get_model_list"})
    out = queries.model_info(ro)
    assert out["application"]["name"] == "RFEM 6.15"
    assert out["model"] == {"model_name": "Frame", "model_path": "C:/models/Frame.rf6"}
    assert out["has_results"] is True
    assert out["api_subscription"] == {"plan": "Pro", "requests_used": 12, "requests_limit": 1000}
    assert "get_model_list failed" in out["errors"]["open_models"]


def test_list_loadings():
    _, ro = app()
    out = queries.list_loadings(ro)
    assert out["load_case"]["count"] == 2
    assert out["load_case"]["items"][0] == {"no": 1, "name": "Self-weight",
                                            "action_category": "ACTION_CATEGORY_PERMANENT_G", "to_solve": True}
    assert out["load_combination"]["count"] == 0


# ---- connection and error mapping ----

def test_count_objects_skips_unknown_types():
    fake, ro = app()
    fake.extra_types = [99999, 99999]  # values this client's ObjectType enum has no name for
    out = queries.count_objects(ro)
    assert out["total"] == 7 and out["counts"] == {"node": 4, "member": 3}
    assert out["unknown_object_types"] == {"99999": 2}


def test_connection_releases_after_each_call():
    made = []
    conn = Connection(attach=lambda: made.append(FakeApp()) or made[-1], keep_alive=0)
    with conn.session() as ro:
        ro.get_application_info()
        assert conn.is_open
    assert not conn.is_open
    assert [c[0] for c in made[0].calls] == ["get_application_info", "close_connection"]
    with conn.session():
        pass
    assert len(made) == 2


def test_connection_keep_alive_reuses_then_closes():
    import time
    made = []
    conn = Connection(attach=lambda: made.append(FakeApp()) or made[-1], keep_alive=0.2)
    with conn.session():
        pass
    with conn.session():
        pass
    assert len(made) == 1 and conn.is_open
    time.sleep(0.5)
    assert not conn.is_open
    assert made[0].calls[-1][0] == "close_connection"


def test_connection_keeps_version_warning():
    conn = Connection(attach=lambda: (FakeApp(), "mismatch"), keep_alive=0)
    with conn.session():
        pass
    assert conn.version_warning == "mismatch"


def test_version_warning_from_client_notice():
    from rfem6_mcp.connection import version_warning
    printed = ("\x1b[93mWARNING:\x1b[0m\nVersion mismatch between dlubal.api client package \x1b[91m2.15.13\x1b[0m "
               "and server application RFEM 6.\nTo ensure full compatibility, please use the client version 2.15.7.\n")
    assert "dlubal.api==2.15.7" in version_warning(printed)
    assert version_warning("") is None


class _GrpcError(Exception):
    def __init__(self, code, detail):
        self._code, self._detail = code, detail

    def code(self):
        return SimpleNamespace(name=self._code)

    def details(self):
        return self._detail


def _fake_session(monkeypatch, server, resets):
    import contextlib
    monkeypatch.setattr(server._connection, "session", lambda: contextlib.nullcontext("app"))
    monkeypatch.setattr(server._connection, "reset", lambda: resets.append(1))
    monkeypatch.setattr(server._connection, "version_warning", None)


def test_unavailable_resets_connection(monkeypatch):
    from rfem6_mcp import server
    resets = []
    _fake_session(monkeypatch, server, resets)

    def boom(_):
        raise _GrpcError("UNAVAILABLE", "connection refused")

    with pytest.raises(RfemNotAvailableError, match="not reachable.*connection refused"):
        server.run_query(boom)
    assert resets == [1]


def test_another_client_connected_is_explained(monkeypatch):
    from rfem6_mcp import server
    resets = []
    _fake_session(monkeypatch, server, resets)

    def boom(_):
        raise _GrpcError("RESOURCE_EXHAUSTED", "Another client is already connected")

    with pytest.raises(RfemError, match="only one API client at a time"):
        server.run_query(boom)
    assert resets == [1]


def test_version_warning_added_to_result(monkeypatch):
    from rfem6_mcp import server
    _fake_session(monkeypatch, server, [])
    monkeypatch.setattr(server._connection, "version_warning", "mismatch")
    assert server.run_query(lambda _: {"a": 1}) == {"warning": "mismatch", "a": 1}
