# claude-managed-agents-mcp

An MCP server that exposes the [Claude Managed Agents](https://docs.claude.com/en/docs/managed-agents) API as tools, so any MCP-capable client (Claude Desktop, Claude Code, etc.) can create and drive managed agents, environments, sessions, files, and memory stores.

## What's inside

Tools, grouped by resource:

- **Agents** — `create_managed_agent`, `get_managed_agent`, `list_managed_agents`, `update_managed_agent`, `list_managed_agent_versions`, `archive_managed_agent`
- **Environments** — `create_environment`, `get_environment`, `list_environments`, `archive_environment`, `delete_environment`
- **Sessions** — `create_session`, `get_session`, `list_sessions`, `archive_session`, `delete_session`
- **Session events** — `send_session_events` (covers `user.message`, `user.interrupt`, `user.tool_confirmation`, `user.custom_tool_result`, `user.define_outcome`), `list_session_events`
- **Files** — `upload_file_content`, `upload_file_from_path`, `list_files`, `download_file`
- **Memory stores** (research preview) — `create_memory_store`, `list_memory_stores`, `list_memories`, `get_memory`, `write_memory`, `update_memory`, `delete_memory`

Resources (reference docs, fetched on demand):

- `managed-agents://reference/tools` — built-in agent toolset names and config shapes
- `managed-agents://reference/environments` — cloud container config, networking modes, pre-installed runtimes
- `managed-agents://reference/sessions` — session lifecycle, full event catalog, outcomes, deliverables

The Managed Agents beta headers (`managed-agents-2026-04-01`, plus `files-api-2025-04-14` and `managed-agents-2026-04-01-research-preview` where needed) are set automatically by the server.

## Requirements

- Python 3.10+
- An Anthropic API key with access to Managed Agents
- [`uv`](https://docs.astral.sh/uv/) (recommended) or `pip`

## Run it

```bash
export ANTHROPIC_API_KEY=sk-ant-...
uv run claude-managed-agents-mcp
```

Or without `uv`:

```bash
pip install -e .
export ANTHROPIC_API_KEY=sk-ant-...
claude-managed-agents-mcp
```

## Claude Desktop configuration

Add the server to Claude Desktop's MCP config (`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS, `%APPDATA%\Claude\claude_desktop_config.json` on Windows):

```json
{
  "mcpServers": {
    "claude-managed-agents": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/claude-managed-agents-neo4j",
        "run",
        "claude-managed-agents-mcp"
      ],
      "env": {
        "ANTHROPIC_API_KEY": "sk-ant-..."
      }
    }
  }
}
```

Replace `/absolute/path/to/claude-managed-agents-neo4j` with the path to this repository on your machine. Restart Claude Desktop; the tools appear under the `claude-managed-agents` MCP server.

If you prefer not to use `uv`, install the package into a virtualenv and point `command` at the resulting `claude-managed-agents-mcp` binary:

```json
{
  "mcpServers": {
    "claude-managed-agents": {
      "command": "/absolute/path/to/.venv/bin/claude-managed-agents-mcp",
      "env": { "ANTHROPIC_API_KEY": "sk-ant-..." }
    }
  }
}
```

## Project layout

```
claude_managed_agents_mcp/
├── __init__.py        # exports main()
├── __main__.py        # enables `python -m claude_managed_agents_mcp`
├── client.py          # httpx wrapper around the Managed Agents REST API
└── server.py          # FastMCP server: tool + resource definitions
pyproject.toml         # package metadata and entry point
```
