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


"""A fake dlubal.api Application that serves canned tables, for tests without RFEM."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pandas as pd
from dlubal.api.common.table import Table
from dlubal.api.common.table_data_pb2 import TableColumn
from dlubal.api.rfem.object_id_pb2 import ObjectId, ObjectIdList
from dlubal.api.rfem.object_type_pb2 import ObjectType


def make_table(columns: list[tuple[str, str, str]], rows: list[list[Any]], warning: str = "") -> Table:
    """columns: (id, name, unit) triples."""
    raw = pd.DataFrame(rows, columns=[c[0] for c in columns])
    df = raw.convert_dtypes()
    for col in raw.columns:  # as dlubal.api does: float columns stay float even when whole numbers
        if pd.api.types.is_float_dtype(raw[col].dtype):
            df[col] = df[col].astype("Float64")
    meta = [TableColumn(id=i, name=n, unit=u) for i, n, u in columns]
    return Table(df, warning, columns=meta)


# Three members: lengths 4, 6 and 5 m, with axial forces for CO1.
MEMBERS = make_table(
    [("no", "No.", ""), ("type", "Member Type", ""), ("length", "Length", "m"), ("cross_section_start", "Section", "")],
    [[1, "TYPE_BEAM", 4.0, 1], [2, "TYPE_BEAM", 6.0, 2], [3, "TYPE_TRUSS", 5.0, 1]],
)

FORCES = make_table(
    [("member_no", "Member", ""), ("location_x", "x", "m"), ("n", "N", "kN"), ("m_y", "My", "kNm")],
    [[1, 0.0, -120.0, 15.5], [1, 4.0, -118.0, -42.25], [2, 0.0, 30.0, 88.123456], [3, 2.5, -5.0, 0.0]],
)

LOAD_CASES = make_table(
    [("no", "No.", ""), ("name", "Name", ""), ("action_category", "Action Category", ""), ("to_solve", "Solve", "")],
    [[1, "Self-weight", "ACTION_CATEGORY_PERMANENT_G", True], [2, "Imposed", "ACTION_CATEGORY_IMPOSED_Q", True]],
)


class FakeApp:
    def __init__(self, fail: set[str] | None = None):
        self.calls: list[tuple[str, Any]] = []
        self.fail = fail or set()
        self.extra_types: list[int] = []  # raw ObjectType values added to get_object_id_list

    def close_connection(self):
        self._record("close_connection")

    def _record(self, name: str, *args: Any) -> None:
        self.calls.append((name, args))
        if name in self.fail:
            raise RuntimeError(f"{name} failed")

    def get_application_info(self):
        self._record("get_application_info")
        return SimpleNamespace(name="RFEM 6.15", version="6.15.0001", full_version="6.15.0001.123", language_name="English")

    def get_model_main_parameters(self):
        self._record("get_model_main_parameters")
        from dlubal.api.common.common_messages_pb2 import ModelMainParameters
        return ModelMainParameters(model_name="Frame", model_path="C:/models/Frame.rf6")

    def get_model_list(self):
        self._record("get_model_list")
        return SimpleNamespace(model_info=[])

    def has_results(self, loading=None):
        self._record("has_results", loading)
        return SimpleNamespace(value=True)

    def get_subscription_info(self):
        self._record("get_subscription_info")
        return SimpleNamespace(subscription_plan="Pro", api_requests_count=12, api_requests_limit=1000)

    def get_object_id_list(self, object_type=None):
        self._record("get_object_id_list", object_type)
        ids = [ObjectId(no=n, object_type=ObjectType.OBJECT_TYPE_NODE) for n in range(1, 5)]
        ids += [ObjectId(no=n, object_type=ObjectType.OBJECT_TYPE_MEMBER) for n in range(1, 4)]
        ids += [ObjectId(no=n, object_type=t) for n, t in enumerate(self.extra_types, 1)]
        return ObjectIdList(object_id=ids)

    def get_object_table(self, object_type, use_current_units=False, loading=None):
        self._record("get_object_table", object_type, loading)
        if object_type == ObjectType.OBJECT_TYPE_MEMBER:
            return MEMBERS
        if object_type == ObjectType.OBJECT_TYPE_LOAD_CASE:
            return LOAD_CASES
        return make_table([("no", "No.", "")], [])

    def get_result_table(self, table, loading):
        self._record("get_result_table", table, loading)
        return FORCES
