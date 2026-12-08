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


"""Guards around the dlubal.api RFEM Application.

The Application client can create, update and delete objects, run the analysis, save and close
models and close RFEM itself, and every model call without a model id acts on whichever RFEM
window is in front. Two guards keep the tools honest:

- `ReadOnlyApplication` exposes only the read methods in `READ_ALLOWLIST`.
- `ScopedApplication` binds every call to one model (by guid): it fills in the model id of every
  model call and refuses a call aimed at another model. Writes (`WRITE_METHODS`) pass only when it
  is bound to a model and was opened for writing; creating and opening models only when allowed.
  Methods in neither list (close_application, close_all_models, delete_all_objects, ...) are refused.
"""

from __future__ import annotations

from typing import Any

from .errors import ReadOnlyViolation

# Methods that only read. Everything else on Application is refused by ReadOnlyApplication.
READ_ALLOWLIST = frozenset({
    "get_application_info",
    "get_subscription_info",
    "get_model_list",
    "get_active_model",
    "get_model_main_parameters",
    "get_base_data",
    "get_object_id_list",
    "get_object_list",
    "get_object_table",
    "get_result_table",
    "has_results",
    "get_mesh_statistics",
    "pop_warnings",
})

# Methods that change a model. ScopedApplication passes them only for its bound model.
WRITE_METHODS = frozenset({
    "create_object_list",
    "update_object_list",
    "delete_object_list",
    "calculate_all",
    "save_model",
    "close_model",
    "set_active_model",
})

# Methods that make a new model rather than act on one.
NEW_MODEL_METHODS = frozenset({"create_model", "open_model"})

# How each model call takes its model: keyword `model_id` (ModelId), keyword `optional_model_id`
# (OptionalModelId) or the first positional argument (ModelId). Calls not listed take no model.
MODEL_ID_KEYWORD = frozenset({
    "get_object_id_list", "get_object_list", "get_object_table", "get_result_table", "has_results",
    "create_object_list", "update_object_list", "delete_object_list", "calculate_all", "save_model", "close_model",
})
OPTIONAL_MODEL_ID_KEYWORD = frozenset({"get_model_main_parameters", "get_base_data", "get_mesh_statistics"})
MODEL_ID_POSITIONAL = frozenset({"set_active_model"})


class ReadOnlyApplication:
    """Wraps an Application (or a fake in tests) and allows only the read methods."""

    __slots__ = ("_target",)

    def __init__(self, target: Any):
        object.__setattr__(self, "_target", target)

    def __getattr__(self, name: str) -> Any:
        if name not in READ_ALLOWLIST:
            raise ReadOnlyViolation(
                f"Refused to call Application.{name}: this call is read-only. It never creates, edits, "
                "deletes, calculates, saves or closes anything in RFEM."
            )
        return getattr(object.__getattribute__(self, "_target"), name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise ReadOnlyViolation(f"Refused to set Application.{name}: this call is read-only.")


def _guid_of(value: Any) -> str:
    return str(getattr(value, "guid", "") or "")


class ScopedApplication:
    """Wraps an Application and binds every model call to one model.

    guid: the model to act on, or None to read the active model (then nothing can be written).
    write: allow WRITE_METHODS (needs a guid). new_models: allow create_model / open_model.
    `model` holds the resolved model (name, guid, path) for responses, or None.
    """

    __slots__ = ("_target", "_guid", "_write", "_new_models", "model")

    def __init__(self, target: Any, guid: str | None = None, write: bool = False, new_models: bool = False,
                 model: Any = None):
        if write and not guid:
            raise ReadOnlyViolation("Refused: a write needs an explicit target model (guid or name).")
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_guid", guid or None)
        object.__setattr__(self, "_write", write)
        object.__setattr__(self, "_new_models", new_models)
        object.__setattr__(self, "model", model)

    @property
    def guid(self) -> str | None:
        return object.__getattribute__(self, "_guid")

    def __getattr__(self, name: str) -> Any:
        target = object.__getattribute__(self, "_target")
        guid = object.__getattribute__(self, "_guid")
        if name in NEW_MODEL_METHODS:
            if not object.__getattribute__(self, "_new_models"):
                raise ReadOnlyViolation(f"Refused to call Application.{name}: this tool does not create or open models.")
            return getattr(target, name)
        if name in WRITE_METHODS:
            if not object.__getattribute__(self, "_write"):
                raise ReadOnlyViolation(f"Refused to call Application.{name}: this tool is read-only.")
        elif name not in READ_ALLOWLIST:
            raise ReadOnlyViolation(f"Refused to call Application.{name}: not allowed through this server "
                                    "(it never closes RFEM, closes all models or deletes all objects).")
        method = getattr(target, name)
        if guid is None or not (name in MODEL_ID_KEYWORD or name in OPTIONAL_MODEL_ID_KEYWORD
                                or name in MODEL_ID_POSITIONAL):
            return method
        return _bind(name, method, guid)

    def __setattr__(self, name: str, value: Any) -> None:
        raise ReadOnlyViolation(f"Refused to set Application.{name}.")


def _bind(name: str, method: Any, guid: str) -> Any:
    """Wrap `method` so it always carries `guid` as its model, and refuses another model."""
    from dlubal.api.common.model_id_pb2 import ModelId, OptionalModelId

    def check(given: Any) -> None:
        if given is not None and _guid_of(given) and _guid_of(given) != guid:
            raise ReadOnlyViolation(f"Refused Application.{name} on model {_guid_of(given)}: this call is bound "
                                    f"to model {guid}.")

    def call(*args: Any, **kwargs: Any) -> Any:
        if name in MODEL_ID_POSITIONAL:
            if args:
                check(args[0])
                args = args[1:]
            check(kwargs.pop("model_id", None))
            return method(ModelId(guid=guid), *args, **kwargs)
        if name in OPTIONAL_MODEL_ID_KEYWORD:
            given = kwargs.pop("optional_model_id", args[0] if args else None)
            check(given)
            return method(optional_model_id=OptionalModelId(guid=guid))
        check(kwargs.get("model_id"))
        kwargs["model_id"] = ModelId(guid=guid)
        return method(*args, **kwargs)

    return call
