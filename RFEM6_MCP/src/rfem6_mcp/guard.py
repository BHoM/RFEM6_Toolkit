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


"""Read-only guard around the dlubal.api RFEM Application.

The Application client can create, update and delete objects, run the analysis, save and close
models and close RFEM itself. `ReadOnlyApplication` exposes only the methods in `READ_ALLOWLIST`
and refuses everything else, so a tool cannot change the model by accident.
"""

from __future__ import annotations

from typing import Any

from .errors import ReadOnlyViolation

# Methods that only read. Everything else on Application (create_*, update_*, delete_*, set_*,
# calculate_*, generate_*, save_model, close_*, open_model, select_objects, import_from,
# export_to, ...) is refused.
READ_ALLOWLIST = frozenset({
    "get_application_info",
    "get_subscription_info",
    "get_model_list",
    "get_active_model",
    "get_model_main_parameters",
    "get_base_data",
    "get_object_id_list",
    "get_object_table",
    "get_result_table",
    "has_results",
    "get_mesh_statistics",
    "pop_warnings",
})


class ReadOnlyApplication:
    """Wraps an Application (or a fake in tests) and allows only the read methods."""

    __slots__ = ("_target",)

    def __init__(self, target: Any):
        object.__setattr__(self, "_target", target)

    def __getattr__(self, name: str) -> Any:
        if name not in READ_ALLOWLIST:
            raise ReadOnlyViolation(
                f"Refused to call Application.{name}: this MCP server is read-only. It never creates, edits, "
                "deletes, calculates, saves or closes anything in RFEM."
            )
        return getattr(object.__getattribute__(self, "_target"), name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise ReadOnlyViolation(f"Refused to set Application.{name}: this MCP server is read-only.")
