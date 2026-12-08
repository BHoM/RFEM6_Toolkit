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


"""Write tools: the model-scoped guard, model resolution and protection, objects as dicts."""

import contextlib
from types import SimpleNamespace

import pytest
from dlubal.api.common.model_id_pb2 import ModelId

from rfem6_mcp import models, objects, server
from rfem6_mcp.errors import ReadOnlyViolation, RfemError
from rfem6_mcp.guard import ScopedApplication

A = SimpleNamespace(name="Scratch", guid="aaaa-1111", path="")
B = SimpleNamespace(name="Live.rf6", guid="bbbb-2222", path="C:/m/Live.rf6")


class WriteFake:
    """Records each call with the model id it carried; serves a model list."""

    def __init__(self, models_open=(A, B), active="bbbb-2222"):
        self.calls = []
        self.models_open = list(models_open)
        self.active = active

    def get_model_list(self):
        self.calls.append(("get_model_list", None))
        return SimpleNamespace(model_info=self.models_open)

    def get_active_model(self):
        return ModelId(guid=self.active)

    def set_active_model(self, model_id):
        self.calls.append(("set_active_model", model_id.guid))
        self.active = model_id.guid

    def pop_warnings(self):
        return []

    def __getattr__(self, name):
        def method(*args, **kwargs):
            mid = kwargs.get("model_id") or kwargs.get("optional_model_id")
            self.calls.append((name, getattr(mid, "guid", None)))
            if name == "get_object_list":
                return list(args[0])
            if name == "calculate_all":
                return SimpleNamespace(succeeded=True, message="", data="")
            if name == "has_results":
                return SimpleNamespace(value=True)
            if name in ("create_model", "open_model"):
                return ModelId(guid="cccc-3333")
            return None
        return method


# ---- guard ----

def test_scoped_guard_injects_model_id_into_reads_and_writes():
    fake = WriteFake()
    app = ScopedApplication(fake, guid="aaaa-1111", write=True)
    app.get_object_table(1, use_current_units=False)
    app.create_object_list([])
    app.get_model_main_parameters()
    app.calculate_all(skip_warnings=True)
    assert fake.calls == [("get_object_table", "aaaa-1111"), ("create_object_list", "aaaa-1111"),
                          ("get_model_main_parameters", "aaaa-1111"), ("calculate_all", "aaaa-1111")]


def test_scoped_guard_refuses_other_model():
    app = ScopedApplication(WriteFake(), guid="aaaa-1111", write=True)
    with pytest.raises(ReadOnlyViolation, match="bound to model aaaa-1111"):
        app.delete_object_list([], model_id=ModelId(guid="bbbb-2222"))


def test_scoped_guard_without_write_refuses_writes():
    app = ScopedApplication(WriteFake(), guid="aaaa-1111")
    with pytest.raises(ReadOnlyViolation, match="read-only"):
        app.update_object_list([])


def test_write_needs_a_model():
    with pytest.raises(ReadOnlyViolation, match="explicit target model"):
        ScopedApplication(WriteFake(), write=True)


@pytest.mark.parametrize("name", ["close_application", "close_all_models", "delete_all_objects", "set_base_data",
                                  "create_model", "open_model", "stub"])
def test_scoped_guard_refuses_dangerous_methods(name):
    with pytest.raises(ReadOnlyViolation):
        getattr(ScopedApplication(WriteFake(), guid="aaaa-1111", write=True), name)


def test_new_model_methods_only_when_allowed():
    assert ScopedApplication(WriteFake(), new_models=True).create_model(name="x").guid == "cccc-3333"


# ---- model resolution ----

def _refs():
    return [models.ModelRef(m.name, m.guid, m.path) for m in (A, B)]


@pytest.mark.parametrize("text,guid", [("aaaa-1111", "aaaa-1111"), ("AAAA-1111", "aaaa-1111"), ("scratch", "aaaa-1111"),
                                       ("Live", "bbbb-2222"), ("live.rf6", "bbbb-2222"), ("C:/m/Live.rf6", "bbbb-2222")])
def test_find_model(text, guid):
    assert models.find_model(_refs(), text).guid == guid


def test_find_model_ambiguous_and_missing():
    twins = _refs() + [models.ModelRef("Scratch", "dddd", "")]
    with pytest.raises(RfemError, match="More than one"):
        models.find_model(twins, "Scratch")
    with pytest.raises(RfemError, match="No open model matches"):
        models.find_model(_refs(), "Nope")


def test_protected_model_refused_for_writes(monkeypatch):
    monkeypatch.setenv("RFEM_MCP_PROTECTED_MODELS", "Live; other")
    with pytest.raises(RfemError, match="protected"):
        models.resolve(WriteFake(), "bbbb-2222", for_write=True)
    assert models.resolve(WriteFake(), "bbbb-2222", for_write=False).name == "Live.rf6"
    assert models.resolve(WriteFake(), "Scratch", for_write=True).guid == "aaaa-1111"


# ---- server: writes always name a model ----

def _fake_server(monkeypatch, fake):
    monkeypatch.setattr(server._connection, "session", lambda: contextlib.nullcontext(fake))
    monkeypatch.setattr(server._connection, "version_warning", None)


def test_write_without_model_is_refused(monkeypatch):
    _fake_server(monkeypatch, WriteFake())
    with pytest.raises(RfemError, match="name it in the model argument"):
        server.run_query(objects.calculate_all, True, model=None, write=True)


def test_write_goes_to_the_named_model_not_the_active_one(monkeypatch):
    fake = WriteFake(active="bbbb-2222")
    _fake_server(monkeypatch, fake)
    out = server.run_query(objects.create_objects, [{"object_type": "node", "no": 1, "coordinate_1": 2.5}],
                           model="Scratch", write=True)
    assert out["model"]["guid"] == "aaaa-1111"
    assert ("create_object_list", "aaaa-1111") in fake.calls
    assert out["created"] == [{"object_type": "node", "no": 1}]


def test_read_with_model_reads_that_model(monkeypatch):
    fake = WriteFake(active="bbbb-2222")
    _fake_server(monkeypatch, fake)
    out = server.run_query(objects.get_objects, "node", [1, 2], None, None, model="Scratch")
    assert out["count"] == 2 and ("get_object_list", "aaaa-1111") in fake.calls


def test_set_active_model_ignores_protection_close_does_not(monkeypatch):
    monkeypatch.setenv("RFEM_MCP_PROTECTED_MODELS", "Scratch")
    fake = WriteFake()
    _fake_server(monkeypatch, fake)
    out = server.run_query(models.set_active_model, model="Scratch", write=True, protect=False)
    assert out["confirmed"] and fake.active == "aaaa-1111"
    with pytest.raises(RfemError, match="protected"):
        server.run_query(models.close_model, False, model="Scratch", write=True)


# ---- objects as dicts ----

def test_to_message_node_and_member():
    short, node = objects.to_message({"object_type": "Nodes", "no": 3, "coordinate_1": 1.5,
                                      "coordinates": {"x": 1.5, "y": 0, "z": -2}})
    assert short == "node" and node.no == 3 and node.coordinate_1 == 1.5 and node.coordinates.z == -2
    _, member = objects.to_message({"object_type": "member", "no": 1, "type": "TYPE_BEAM", "line": 1,
                                    "rotation_specification_type": "ROTATION_SPECIFICATION_TYPE_TO_NODE",
                                    "rotation_help_node": 9})
    assert member.rotation_help_node == 9 and member.HasField("type")
    assert not member.HasField("cross_section_start")  # unset stays unset: updates change only what is given


@pytest.mark.parametrize("item,match", [
    ({"no": 1}, "no object_type"),
    ({"object_type": "node"}, "give its number"),
    ({"object_type": "node", "no": 0}, "give its number"),
    ({"object_type": "nodal_load", "no": 1}, "load_case"),
    ({"object_type": "node", "no": 1, "cordinate_1": 2}, "coordinate_1"),
    ({"object_type": "member", "no": 1, "type": "TYPE_NOPE"}, "TYPE_NOPE"),
    ({"object_type": "nodez", "no": 1}, "Unknown object type"),
])
def test_to_message_errors(item, match):
    with pytest.raises(RfemError, match=match):
        objects.to_message(item)


def test_duplicates_and_empty_updates_refused():
    with pytest.raises(RfemError, match="listed twice"):
        objects.create_objects(WriteFake(), [{"object_type": "node", "no": 1}, {"object_type": "nodes", "no": 1}])
    with pytest.raises(RfemError, match="at least one field"):
        objects.update_objects(WriteFake(), [{"object_type": "node", "no": 1}])


def test_delete_sends_keys_only():
    sent = []
    fake = WriteFake()
    fake.delete_object_list = lambda objs, **kw: sent.extend(objs)
    out = objects.delete_objects(fake, [{"object_type": "nodal_load", "no": 2, "load_case": 1, "nodes": [4]}])
    assert out["deleted"] == [{"object_type": "nodal_load", "no": 2, "load_case": 1}]
    assert sorted(f.name for f, _ in sent[0].ListFields()) == ["load_case", "no"]


def test_message_class_covers_core_types():
    for t in ["node", "line", "member", "material", "cross_section", "thickness", "surface", "nodal_support",
              "line_support", "member_hinge", "load_case", "load_combination", "static_analysis_settings",
              "nodal_load", "member_load", "line_load", "surface_load"]:
        assert "no" in objects.message_class(t).DESCRIPTOR.fields_by_name, t


def test_describe_object_type():
    out = objects.describe_object_type("member", "rotation plane")
    names = {f["name"]: f for f in out["fields"]}
    assert "ROTATION_PLANE_TYPE_ROTATION_PLANE_XY" in names["rotation_plane_type"]["values"]
    assert objects.describe_object_type("nodal_load")["needs_load_case"] is True
