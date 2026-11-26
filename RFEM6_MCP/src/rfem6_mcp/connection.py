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


"""Connect to the gRPC API server of the RFEM 6 instance running on this machine.

The server never launches, closes, saves or edits RFEM. It reuses one gRPC channel; gRPC
reconnects by itself if RFEM is restarted on the same port.

The API key comes from %LocalAppData%\\Dlubal\\api\\config.ini (the same file the BHoM RFEM6
adapter reads): its `default` entry, or the entry named by RFEM_MCP_API_KEY_NAME.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import os
import sys
from typing import Any, Callable, TypeVar

from .errors import RfemNotAvailableError
from .guard import ReadOnlyApplication

DEFAULT_PORT = 9000

T = TypeVar("T")


def settings() -> tuple[int, str | None]:
    """Port and API key name from the environment."""
    raw_port = os.environ.get("RFEM_MCP_PORT", "").strip()
    try:
        port = int(raw_port) if raw_port else DEFAULT_PORT
    except ValueError:
        raise RfemNotAvailableError(f"RFEM_MCP_PORT must be a number, not '{raw_port}'.") from None
    key_name = os.environ.get("RFEM_MCP_API_KEY_NAME", "").strip() or None
    return port, key_name


def _attach() -> Any:
    """Return a connected dlubal.api RFEM Application."""
    port, key_name = settings()
    try:
        from dlubal.api import rfem
    except ImportError as e:
        raise RfemNotAvailableError(f"The dlubal.api package is not available ({e}).") from e

    try:
        # Application() prints a version-mismatch warning to stdout, which is the MCP channel.
        with contextlib.redirect_stdout(sys.stderr):
            return rfem.Application(api_key_name=key_name, port=port)
    except Exception as e:
        raise RfemNotAvailableError(
            f"Could not connect to the RFEM API on 127.0.0.1:{port}. Open RFEM 6 and make sure its API server "
            "is running on that port (set RFEM_MCP_PORT if it uses another one). If the error mentions "
            "authentication, check the API key in %LocalAppData%\\Dlubal\\api\\config.ini. "
            f"Detail: {e}"
        ) from e


class Connection:
    """Caches the Application. `reset()` drops it so the next call connects again."""

    def __init__(self, attach: Callable[[], Any] = _attach):
        self._attach = attach
        self._raw: Any = None

    def app(self) -> ReadOnlyApplication:
        if self._raw is None:
            self._raw = self._attach()
        return ReadOnlyApplication(self._raw)

    def reset(self) -> None:
        raw, self._raw = self._raw, None
        if raw is not None:
            with contextlib.suppress(Exception):
                raw.close_connection()


class Worker:
    """One thread for every API call, so calls never overlap inside RFEM."""

    def __init__(self) -> None:
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="rfem-api")

    def submit(self, fn: Callable[..., T], *args: Any) -> concurrent.futures.Future[T]:
        return self._executor.submit(fn, *args)
