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


import pytest
from dlubal.api.rfem.object_type_pb2 import ObjectType
from dlubal.api.rfem.results.result_table_pb2 import ResultTable

from rfem6_mcp import naming
from rfem6_mcp.errors import ReadOnlyViolation, RfemError
from rfem6_mcp.guard import ReadOnlyApplication

from fakes import FakeApp


# ---- guard ----

def test_guard_allows_reads():
    app = ReadOnlyApplication(FakeApp())
    assert app.get_subscription_info().api_requests_limit == 1000


@pytest.mark.parametrize("name", ["create_object", "update_object_list", "delete_all_objects", "calculate_all",
                                  "save_model", "close_model", "close_application", "set_base_data", "select_objects",
                                  "stub"])
def test_guard_refuses_everything_else(name):
    with pytest.raises(ReadOnlyViolation, match="read-only"):
        getattr(ReadOnlyApplication(FakeApp()), name)


def test_guard_refuses_attribute_writes():
    with pytest.raises(ReadOnlyViolation):
        ReadOnlyApplication(FakeApp()).port = 1


# ---- object types ----

@pytest.mark.parametrize("text", ["member", "Members", "MEMBER", "object_type_member", " member "])
def test_resolve_object_type(text):
    assert naming.resolve_object_type(text) == ObjectType.OBJECT_TYPE_MEMBER


def test_resolve_object_type_with_spaces():
    assert naming.resolve_object_type("cross section") == ObjectType.OBJECT_TYPE_CROSS_SECTION
    assert naming.resolve_object_type("nodal supports") == ObjectType.OBJECT_TYPE_NODAL_SUPPORT


def test_unknown_object_type_suggests():
    with pytest.raises(RfemError, match="Did you mean: .*MEMBER"):
        naming.resolve_object_type("membr")


def test_list_object_types_search():
    found = naming.list_object_types("nodal support")["object_types"]
    assert "nodal_support" in found
    assert all("nodal" in n and "support" in n for n in found)


# ---- result tables ----

@pytest.mark.parametrize("text", ["static_analysis_nodes_support_forces", "Static analysis nodes support forces",
                                  "STATIC_ANALYSIS_NODES_SUPPORT_FORCES_TABLE"])
def test_resolve_result_table(text):
    assert naming.resolve_result_table(text) == ResultTable.STATIC_ANALYSIS_NODES_SUPPORT_FORCES_TABLE


def test_unknown_result_table_suggests():
    with pytest.raises(RfemError, match="list_result_tables"):
        naming.resolve_result_table("static nodes suport")


def test_list_result_tables_search():
    found = naming.list_result_tables("static members internal forces")["result_tables"]
    assert "static_analysis_members_internal_forces" in found


# ---- loadings ----

@pytest.mark.parametrize("text,no,kind", [("LC1", 1, "LOAD_CASE"), ("co 12", 12, "LOAD_COMBINATION"),
                                          ("RC3", 3, "RESULT_COMBINATION"), ("ds2", 2, "DESIGN_SITUATION")])
def test_parse_loading(text, no, kind):
    loading = naming.parse_loading(text)
    assert loading.no == no
    assert loading.object_type == ObjectType.Value("OBJECT_TYPE_" + kind)
    assert naming.loading_label(loading.object_type, loading.no) == text.upper().replace(" ", "")


@pytest.mark.parametrize("text", ["", "1", "load case 1", "XX1", "CO"])
def test_bad_loading(text):
    with pytest.raises(RfemError, match="LC1"):
        naming.parse_loading(text)
