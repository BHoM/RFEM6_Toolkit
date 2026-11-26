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


"""Call every tool against the running RFEM and print a short summary of each response.

Usage: uv run python scripts/call_tools.py [loading]   (loading defaults to the first load case)
About 15 API requests in total.
"""

from __future__ import annotations

import asyncio
import json
import sys

from rfem6_mcp import server


async def show(label: str, coro) -> dict:
    try:
        text = await coro
    except Exception as e:
        print(f"--- {label}: ERROR {type(e).__name__}: {e}")
        return {}
    data = json.loads(text)
    preview = json.dumps(data, ensure_ascii=False)
    print(f"--- {label} ({len(text)} chars)\n{preview[:1500]}{' ...' if len(preview) > 1500 else ''}\n")
    return data


async def main() -> None:
    await show("model_info", server.model_info())
    await show("count_objects", server.count_objects())
    await show("list_object_types('support')", server.list_object_types("support"))
    await show("get_object_table(node)", server.get_object_table("node", max_rows=3))
    await show("get_object_table(member)", server.get_object_table("member", max_rows=3))
    await show("get_object_table(material)", server.get_object_table("material", max_rows=5))
    await show("get_object_table(cross_section)", server.get_object_table("cross_section", max_rows=5))
    loadings = await show("list_loadings", server.list_loadings(limit=10))

    loading = sys.argv[1] if len(sys.argv) > 1 else None
    if not loading:
        items = loadings.get("load_case", {}).get("items") or []
        loading = f"LC{items[0]['no']}" if items else "LC1"
    await show("list_result_tables('static support forces')", server.list_result_tables("static support forces"))
    await show(f"get_result_table(nodes support forces, {loading})",
               server.get_result_table("static_analysis_nodes_support_forces", loading, max_rows=5))
    await show(f"get_result_table(members internal forces, {loading})",
               server.get_result_table("static_analysis_members_internal_forces", loading, max_rows=5))
    await show("export_table(member)", server.export_table("object", "member"))
    await show("refused write (guard)", server.call(lambda app: app.calculate_all(skip_warnings=True)))
    await show("model_info again (request count)", server.model_info())


if __name__ == "__main__":
    asyncio.run(main())
