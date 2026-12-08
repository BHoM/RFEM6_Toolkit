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

The server never launches or closes RFEM itself. What a tool may do with a model is decided by
the guards in guard.py, which server.py wraps around the connected Application.

RFEM's API server accepts one client at a time, so the connection is opened for each tool call
and closed again straight after it (or after RFEM_MCP_KEEP_ALIVE idle seconds, if set). That
leaves RFEM free for the BHoM RFEM6 adapter and for scripts between calls.

The API key comes from %LocalAppData%\\Dlubal\\api\\config.ini (the same file the BHoM RFEM6
adapter reads): its `default` entry, or the entry named by RFEM_MCP_API_KEY_NAME.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import io
import os
import re
import sys
import threading
from typing import Any, Callable, Iterator, TypeVar

from .errors import RfemNotAvailableError, describe_grpc_failure

DEFAULT_PORT = 9000

T = TypeVar("T")

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_WANTED_CLIENT = re.compile(r"client version (2\.\d+\.\d+)")


def settings() -> tuple[int, str | None]:
    """Port and API key name from the environment."""
    raw_port = os.environ.get("RFEM_MCP_PORT", "").strip()
    try:
        port = int(raw_port) if raw_port else DEFAULT_PORT
    except ValueError:
        raise RfemNotAvailableError(f"RFEM_MCP_PORT must be a number, not '{raw_port}'.") from None
    key_name = os.environ.get("RFEM_MCP_API_KEY_NAME", "").strip() or None
    return port, key_name


def keep_alive_seconds() -> float:
    """Seconds to keep the connection open after a call. 0 (default) closes it straight away."""
    raw = os.environ.get("RFEM_MCP_KEEP_ALIVE", "").strip()
    try:
        return max(0.0, float(raw)) if raw else 0.0
    except ValueError:
        raise RfemNotAvailableError(f"RFEM_MCP_KEEP_ALIVE must be a number of seconds, not '{raw}'.") from None


def client_version() -> str:
    try:
        from importlib.metadata import version
        return version("dlubal.api")
    except Exception:
        return "unknown"


def version_warning(printed: str) -> str | None:
    """Turn the mismatch notice that dlubal.api prints on connect into one clear sentence."""
    text = _ANSI.sub("", printed)
    if "Version mismatch" not in text:
        return None
    wanted = _WANTED_CLIENT.search(text)
    want = wanted.group(1) if wanted else "the version RFEM serves"
    return (f"dlubal.api client {client_version()} does not match the API version of the running RFEM ({want}). "
            "Values read through this server may be missing or wrong (fields the two versions encode differently). "
            f"Reinstall rfem6-mcp with dlubal.api=={want} pinned in pyproject.toml.")


def _attach() -> tuple[Any, str | None]:
    """Return a connected dlubal.api RFEM Application, and a warning if the client does not match RFEM."""
    port, key_name = settings()
    try:
        from dlubal.api import rfem
    except ImportError as e:
        raise RfemNotAvailableError(f"The dlubal.api package is not available ({e}).") from e

    printed = io.StringIO()
    try:
        # Application() prints a version-mismatch notice to stdout, which is the MCP channel: capture it.
        with contextlib.redirect_stdout(printed):
            app = rfem.Application(api_key_name=key_name, port=port)
    except Exception as e:
        known = describe_grpc_failure(str(e), str(e))
        if known:
            raise RfemNotAvailableError(known) from e
        raise RfemNotAvailableError(
            f"Could not connect to the RFEM API on 127.0.0.1:{port}. Open RFEM 6 and make sure its API server "
            "is running on that port (set RFEM_MCP_PORT if it uses another one). If the error mentions "
            "authentication, check the API key in %LocalAppData%\\Dlubal\\api\\config.ini. "
            f"Detail: {e}"
        ) from e
    warning = version_warning(printed.getvalue())
    if warning:
        print(f"rfem6-mcp: {warning}", file=sys.stderr)
    return app, warning


def _close(raw: Any) -> None:
    """Tell RFEM this client is done, then close the gRPC channel. Never raises."""
    with contextlib.suppress(Exception):
        raw.close_connection()
    channel = getattr(raw, "channel", None)
    if channel is not None:
        with contextlib.suppress(Exception):
            channel.close()


class Connection:
    """Opens the Application for a call and releases it afterwards, because RFEM serves one client at a time.

    `session()` yields the connected Application (server.py wraps it in a guard); on exit the connection closes at once (keep_alive 0, the default)
    or after keep_alive idle seconds. `reset()` closes it now. `version_warning` holds the client/RFEM
    mismatch found on the last connect, if any.
    """

    def __init__(self, attach: Callable[[], Any] = _attach, keep_alive: float | None = None):
        self._attach = attach
        self._keep_alive = keep_alive
        self._raw: Any = None
        self._busy = False
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self.version_warning: str | None = None

    @property
    def is_open(self) -> bool:
        return self._raw is not None

    @contextlib.contextmanager
    def session(self) -> Iterator[Any]:
        with self._lock:
            self._cancel_timer()
            self._busy = True
            try:
                if self._raw is None:
                    got = self._attach()
                    self._raw, self.version_warning = got if isinstance(got, tuple) else (got, None)
                raw = self._raw
            except BaseException:
                self._busy = False
                raise
        try:
            yield raw
        finally:
            self._release()

    def _release(self) -> None:
        keep = keep_alive_seconds() if self._keep_alive is None else self._keep_alive
        with self._lock:
            self._busy = False
            if keep <= 0:
                self._close_locked()
            else:
                self._timer = threading.Timer(keep, self._close_if_idle)
                self._timer.daemon = True
                self._timer.start()

    def _close_if_idle(self) -> None:
        with self._lock:
            if not self._busy:
                self._close_locked()

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _close_locked(self) -> None:
        self._cancel_timer()
        raw, self._raw = self._raw, None
        if raw is not None:
            _close(raw)

    def reset(self) -> None:
        with self._lock:
            self._close_locked()


class Worker:
    """One thread for every API call, so calls never overlap inside RFEM."""

    def __init__(self) -> None:
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="rfem-api")

    def submit(self, fn: Callable[..., T], *args: Any) -> concurrent.futures.Future[T]:
        return self._executor.submit(fn, *args)
