# rfem6-mcp

A read-only [Model Context Protocol](https://modelcontextprotocol.io) server that lets Claude Code (or any MCP client) query the model open in Dlubal RFEM 6 on your machine.

```
Claude Code --MCP stdio--> rfem6-mcp (Python) --gRPC (dlubal.api)--> running RFEM 6
```

There is no RFEM plugin. The server connects to the API server of the RFEM instance that is already open and reads the **active model**. It never creates, edits, deletes, calculates, saves or closes anything: a guard lets through only the read methods of the `dlubal.api` client.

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

Every RFEM read counts against your Dlubal API request quota, so each tool reads one table once and filters locally.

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
| `RFEM_MCP_KEEP_ALIVE` | `0` | Seconds to keep the RFEM connection open after a call (0 = disconnect at once). Each new connection makes one extra `get_application_info` call (the client's version check). |

## Develop

```powershell
cd RFEM6_MCP
uv sync
uv run pytest
uv run python scripts/call_tools.py      # calls every tool against the running RFEM
```

The unit tests use a fake Application and run without RFEM.
