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


"""Exceptions raised by the server. Their messages go to the MCP client as tool errors."""


class RfemError(Exception):
    """A tool call failed for a reason the user can act on."""


class RfemNotAvailableError(RfemError):
    """RFEM is not running, its API server is off, or no model is open."""


class ReadOnlyViolation(RfemError):
    """A tool tried to call an API method outside the read-only allowlist."""


ONE_CLIENT = (
    "RFEM accepts only one API client at a time, and another one is connected now (for example the BHoM RFEM6 "
    "adapter in Grasshopper, or a Python script using dlubal.api). Disconnect that client and call again; this "
    "server connects only for the length of each call."
)


def describe_grpc_failure(code: str | None, detail: str) -> str | None:
    """A clear message for gRPC failures the user can fix, or None. `code` is a status name or a whole error text."""
    code, low = code or "", detail.lower()
    if "already connected" in low or "another client" in low:
        return f"{ONE_CLIENT} RFEM said: {detail}"
    if "RESOURCE_EXHAUSTED" in code:
        return ("RFEM refused the request (RESOURCE_EXHAUSTED): either another API client is connected (RFEM serves "
                "one at a time) or the Dlubal API request quota is used up (model_info shows it). "
                f"RFEM said: {detail}")
    return None
