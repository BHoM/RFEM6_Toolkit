# rfem6-mcp

A [Model Context Protocol](https://modelcontextprotocol.io) server that lets Claude Code (or any MCP client) read and edit the models open in Dlubal RFEM 6 on your machine.

```
Claude Code --MCP stdio--> rfem6-mcp (Python) --gRPC (dlubal.api)--> running RFEM 6
```

There is no RFEM plugin. The server connects to the API server of the RFEM instance that is already open. Read tools read the **active model**, or the model named in `model` (guid or name). Write tools need an explicit `model` and act only on that model. A guard binds each call to one model id and lets through only the `dlubal.api` methods the tool needs. `close_application`, `close_all_models`, `delete_all_objects` and other bulk calls are always refused.

Models named in `RFEM_MCP_PROTECTED_MODELS` cannot be written to, calculated, saved or closed through the server. Writes are not atomic: RFEM may apply the objects before the first failing one.

## Tools

| Tool | API requests | What it returns |
|---|---|---|
| `model_info` | 5 | RFEM version, active model (name, path, project), open models, whether results exist, Dlubal API plan with requests used and the limit |
| `count_objects` | 1 | Object counts by type (nodes, lines, members, surfaces, materials, sections, load cases...) |
| `list_object_types` | 0 | Object type names for `get_object_table`, with a word search |
| `get_object_table` | 1 | One object table (as in the RFEM tables) in SI units, filtered (`where`), sorted (`sort_by`, `by_abs`), projected (`columns`) and capped (`max_rows`), with min/max stats over all matched rows |
| `list_loadings` | 4 | Load cases, load combinations, design situations and result combinations |
| `list_result_tables` | 0 | Result table names for `get_result_table`, with a word search |
| `get_result_table` | 1 | One result table for one loading (`LC1`, `CO3`, `RC1`, `DS1`), filtered, sorted and capped, with units per column |
| `export_table` | 1 | Every matched row of an object or result table to CSV (units in the header), at full precision |
| `describe_object_type` | 0 | Fields, types and enum values of an object type, for writing objects |
| `get_objects` | 1 | Objects of one type as API messages (the field names that write tools take), optionally by number and fields |
| `list_models` | 2 | Open models with name, guid, path, and active and protected flags |
| `create_model` | 2 | New model, optionally from a template |
| `open_model` | 2 | Open an `.rf6` file |
| `save_model` | 3 | Save a model to its path or to a new `.rf6` path, optionally with results and mesh |
| `close_model` | 2 | Close a model, saving or discarding changes |
| `set_active_model` | 3 | Make a model active. RFEM may bring another window to the front on the next connection |
| `create_objects` | 2 | Create objects (nodes, lines, members, sections, materials, supports, load cases, loads...) from dicts |
| `update_objects` | 2 | Change only the fields given |
| `delete_objects` | 2 | Delete objects by type and number (and load case for loads) |
| `calculate_all` | 3 | Calculate all, returning success, RFEM's message and whether results exist |

Read tools that take `model` cost one more request to resolve it. Every RFEM call counts against your Dlubal API request quota, so each tool reads one table once and filters locally.

## Requirements

- Windows, RFEM 6.15 with its API server running (default port 9000).
- A Dlubal API key in `%LocalAppData%\Dlubal\api\config.ini` (`[api_keys]`, entry `default`). The BHoM RFEM6 adapter uses the same file.
- [uv](https://docs.astral.sh/uv/). Python is installed by uv.
- `dlubal.api` must match the API version of the installed RFEM build exactly (RFEM 6.15.0007 serves 2.15.7; 2.15.13 numbers `ObjectType` differently and drops member fields). Change the pin in `pyproject.toml` when RFEM is updated. On a mismatch every tool response carries a `warning`.
- RFEM serves one API client at a time. The server connects for each call and disconnects straight after, so the BHoM adapter and scripts can connect between calls. If another client holds RFEM, the tool error says so.

## Install

```powershell
uv tool install --force C:\path\to\RFEM6_Toolkit\RFEM6_MCP
```

Register it with Claude Code (user scope):

```powershell
claude mcp add --scope user rfem6 -- rfem6-mcp
```

Optional environment variables:

| Variable | Default | Use |
|---|---|---|
| `RFEM_MCP_PORT` | `9000` | Port of the RFEM API server |
| `RFEM_MCP_API_KEY_NAME` | `default` entry | Name of another key in `config.ini` |
| `RFEM_MCP_PROTECTED_MODELS` | none | `;`-separated model names, guids or paths that write tools refuse |
| `RFEM_MCP_KEEP_ALIVE` | `0` | Seconds to keep the RFEM connection open after a call (0 = disconnect at once). Each new connection makes one extra `get_application_info` call (the client's version check). |

## Develop

```powershell
cd RFEM6_MCP
uv sync
uv run pytest
uv run python scripts/call_tools.py      # calls every tool against the running RFEM
```

The unit tests use a fake Application and run without RFEM.
