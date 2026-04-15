"""MCP server exposing Claude Managed Agents API operations as tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from .client import ManagedAgentsClient


mcp = FastMCP("claude-managed-agents")
_client = ManagedAgentsClient()


def main() -> None:
    """Entry point for the `claude-managed-agents-mcp` console script."""
    mcp.run()


TOOLS_REFERENCE = """# Managed Agents — Tools reference

All requests require the `managed-agents-2026-04-01` beta header (handled by this server).

## Built-in agent toolset

Enable the full toolset with a tools entry of `{"type": "agent_toolset_20260401"}`.
All tools below are enabled by default when the toolset is included.

| Name        | Description                                   |
|-------------|-----------------------------------------------|
| bash        | Execute bash commands in a shell session      |
| read        | Read a file from the local filesystem         |
| write       | Write a file to the local filesystem          |
| edit        | Perform string replacement in a file          |
| glob        | Fast file pattern matching                    |
| grep        | Text search using regex patterns              |
| web_fetch   | Fetch content from a URL                      |
| web_search  | Search the web for information                |

### Disable specific tools
```json
{
  "type": "agent_toolset_20260401",
  "configs": [
    {"name": "web_fetch", "enabled": false},
    {"name": "web_search", "enabled": false}
  ]
}
```

### Enable only specific tools (default off)
```json
{
  "type": "agent_toolset_20260401",
  "default_config": {"enabled": false},
  "configs": [
    {"name": "bash", "enabled": true},
    {"name": "read", "enabled": true},
    {"name": "write", "enabled": true}
  ]
}
```

## Custom tools

Custom tools are executed by the calling application, not by the managed agent
runtime. The agent emits a structured tool-use request and your code supplies
the result back into the session.

```json
{
  "type": "custom",
  "name": "get_weather",
  "description": "Get current weather for a location",
  "input_schema": {
    "type": "object",
    "properties": {
      "location": {"type": "string", "description": "City name"}
    },
    "required": ["location"]
  }
}
```

### Best practices for custom tool definitions
- Write extremely detailed descriptions (3–4+ sentences): what the tool does,
  when to use it and when not to, what each parameter means, caveats.
- Consolidate related operations into fewer tools with an `action` parameter
  rather than one tool per verb (avoid `create_pr`/`review_pr`/`merge_pr`).
- Namespace tool names by resource when they span services (e.g. `db_query`,
  `storage_read`) so selection stays unambiguous as the surface grows.
- Return only high-signal information — stable semantic ids, not opaque
  internal references, and only the fields the model needs for its next step.
"""


@mcp.resource("managed-agents://reference/tools")
def tools_reference() -> str:
    """Reference doc covering the built-in agent toolset (names, configs format)
    and custom tool definitions. Fetch this before calling `create_managed_agent`
    if you need to know which tool names are valid or how to shape `configs`."""
    return TOOLS_REFERENCE


ENVIRONMENTS_REFERENCE = """# Managed Agents — Environments reference

Environments define the cloud container your agent runs in. Create once,
reference by id from each session. Multiple sessions can share an
environment, but each session gets its own isolated container instance —
sessions never share filesystem state.

## Config shape

```json
{
  "name": "unique-env-name",
  "config": {
    "type": "cloud",
    "packages": { "pip": ["pandas"], "npm": ["express"] },
    "networking": { "type": "unrestricted" }
  }
}
```

`name` must be unique per org+workspace. Environments are not versioned.

## Packages

Pre-install packages before the agent starts. Cached across sessions that
share the environment. If multiple managers are specified, they run in
alphabetical order: apt → cargo → gem → go → npm → pip. Versions can be
pinned using each ecosystem's usual syntax; default is latest.

| Field  | Package manager | Example                                      |
|--------|-----------------|----------------------------------------------|
| apt    | apt-get         | `"ffmpeg"`                                   |
| cargo  | cargo           | `"ripgrep@14.0.0"`                           |
| gem    | gem             | `"rails:7.1.0"`                              |
| go     | go modules      | `"golang.org/x/tools/cmd/goimports@latest"`  |
| npm    | npm             | `"express@4.18.0"`                           |
| pip    | pip             | `"pandas==2.2.0"`                            |

## Networking

Controls outbound network access from the container. Does NOT affect the
`web_search` / `web_fetch` tools' allowed domains.

- `{"type": "unrestricted"}` — full outbound (minus a safety blocklist). Default.
- `{"type": "limited", "allowed_hosts": [...], "allow_mcp_servers": bool, "allow_package_managers": bool}`
  - `allowed_hosts` entries must be HTTPS-prefixed.
  - `allow_mcp_servers` — permit outbound to the agent's MCP server endpoints. Default false.
  - `allow_package_managers` — permit outbound to public registries (PyPI, npm, …). Default false.

For production, prefer `limited` with an explicit allowlist (principle of
least privilege).

## Lifecycle

- Environments persist until archived or deleted.
- Archive makes the environment read-only; existing sessions continue.
- Delete only works if no sessions reference the environment.

## Pre-installed runtimes and tools

Cloud containers ship on **Ubuntu 22.04 LTS (x86_64)**, up to **8 GB RAM** and
**10 GB disk**. Network is disabled by default and enabled via env config.

Languages: Python 3.12+ (pip, uv), Node.js 20+ (npm, yarn, pnpm), Go 1.22+,
Rust 1.77+ (cargo), Java 21+ (maven, gradle), Ruby 3.3+ (bundler, gem),
PHP 8.3+ (composer), C/C++ via GCC 13+ (make, cmake).

Databases: SQLite (fully available), `psql` client, `redis-cli`.
Database *servers* are NOT running by default — clients are for connecting
to external instances.

System: git, curl, wget, jq, tar/zip/unzip, ssh/scp, tmux, screen.
Dev: make, cmake, docker (limited), ripgrep (rg), tree, htop.
Text: sed, awk, grep, vim, nano, diff, patch.
"""


@mcp.resource("managed-agents://reference/environments")
def environments_reference() -> str:
    """Reference doc covering cloud environment config: packages, networking
    modes, lifecycle, and the list of pre-installed runtimes/tools in the
    container. Fetch this before calling `create_environment` if you need to
    know valid package managers, networking shape, or what's pre-installed."""
    return ENVIRONMENTS_REFERENCE


# ---- Environment tools ------------------------------------------------------


@mcp.tool()
def create_environment(
    name: str,
    packages: dict[str, list[str]] | None = None,
    networking: dict[str, Any] | None = None,
) -> dict:
    """Create a cloud environment that sessions can reference.

    `name` must be unique within the org+workspace. The container runs on
    Ubuntu 22.04 LTS (x86_64) and ships with Python/Node/Go/Rust/Java/Ruby/
    PHP/C toolchains, git, ripgrep, jq, SQLite, and psql/redis clients.

    `packages` pre-installs dependencies before the agent starts and caches
    them across sessions sharing the environment. Keys are package managers:
    `apt`, `cargo`, `gem`, `go`, `npm`, `pip`. Values are lists of package
    specs; pin versions using each ecosystem's syntax (e.g. `"pandas==2.2.0"`,
    `"express@4.18.0"`). Default is latest.

    `networking` controls outbound access from the container. Defaults to
    `{"type": "unrestricted"}`. For production use
    `{"type": "limited", "allowed_hosts": ["https://api.example.com"],
       "allow_mcp_servers": true, "allow_package_managers": true}`.
    Does NOT affect the web_search/web_fetch tool allowlists.

    See the `managed-agents://reference/environments` resource for full details.
    """
    config: dict[str, Any] = {"type": "cloud"}
    if packages is not None:
        config["packages"] = packages
    config["networking"] = networking or {"type": "unrestricted"}
    return _client.create_environment({"name": name, "config": config})


@mcp.tool()
def get_environment(environment_id: str) -> dict:
    """Fetch the current configuration of a cloud environment by id."""
    return _client.get_environment(environment_id)


@mcp.tool()
def list_environments(limit: int = 20) -> dict:
    """List cloud environments in the workspace."""
    return _client.list_environments(limit=limit)


@mcp.tool()
def archive_environment(environment_id: str) -> dict:
    """Archive a cloud environment.

    Read-only after archiving — existing sessions keep running, but new
    sessions cannot reference it. Confirm with the user first.
    """
    return _client.archive_environment(environment_id)


@mcp.tool()
def delete_environment(environment_id: str) -> dict:
    """Delete a cloud environment.

    Only succeeds if no sessions still reference it. Destructive — confirm
    with the user before calling. Prefer `archive_environment` if any
    session might still be using it.
    """
    return _client.delete_environment(environment_id)


@mcp.tool()
def create_managed_agent(
    name: str,
    model: str = "claude-sonnet-4-6",
    system: str | None = None,
    description: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    mcp_servers: list[dict[str, Any]] | None = None,
    skills: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict:
    """Create a new Claude Managed Agent.

    `tools` items may be:
      - Built-in toolset: `{"type": "agent_toolset_20260401"}`. Contains
        bash, read, write, edit, glob, grep, web_fetch, web_search — all
        enabled by default. Disable individual tools with a `configs` array
        of `{"name": <tool>, "enabled": false}` entries, or invert the
        default with `default_config: {"enabled": false}` and enable a
        whitelist via `configs`.
      - Custom tool: `{"type": "custom", "name", "description",
        "input_schema"}`. Executed by the calling application, not the
        managed runtime.
      - MCP toolset: `{"type": "mcp_toolset", "mcp_server_name"}` — the
        name must match an entry in `mcp_servers`.

    MCP servers are declared in `mcp_servers` as
    `{"type": "url", "name", "url"}`. Skills accept
    `{"type": "anthropic", "skill_id"}` or
    `{"type": "custom", "skill_id", "version"}`.

    For the full built-in tool list and config schema, fetch the
    `managed-agents://reference/tools` resource.
    """
    payload: dict[str, Any] = {"name": name, "model": model}
    for key, value in (
        ("system", system),
        ("description", description),
        ("tools", tools),
        ("mcp_servers", mcp_servers),
        ("skills", skills),
        ("metadata", metadata),
    ):
        if value is not None:
            payload[key] = value
    return _client.create_agent(payload)


@mcp.tool()
def get_managed_agent(agent_id: str) -> dict:
    """Fetch the current configuration of a managed agent by id."""
    return _client.get_agent(agent_id)


@mcp.tool()
def list_managed_agents(limit: int = 20) -> dict:
    """List managed agents in the workspace."""
    return _client.list_agents(limit=limit)


@mcp.tool()
def update_managed_agent(
    agent_id: str,
    version: int,
    name: str | None = None,
    model: str | None = None,
    system: str | None = None,
    description: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    mcp_servers: list[dict[str, Any]] | None = None,
    skills: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict:
    """Update a managed agent, producing a new version.

    Pass the current `version` for optimistic concurrency — fetch it with
    `get_managed_agent` if you don't know it. Omitted fields are preserved;
    array fields (tools, mcp_servers, skills) are fully replaced when provided.
    """
    payload: dict[str, Any] = {"version": version}
    for key, value in (
        ("name", name),
        ("model", model),
        ("system", system),
        ("description", description),
        ("tools", tools),
        ("mcp_servers", mcp_servers),
        ("skills", skills),
        ("metadata", metadata),
    ):
        if value is not None:
            payload[key] = value
    return _client.update_agent(agent_id, payload)


@mcp.tool()
def list_managed_agent_versions(agent_id: str, limit: int = 20) -> dict:
    """List the full version history of a managed agent."""
    return _client.list_agent_versions(agent_id, limit=limit)


@mcp.tool()
def archive_managed_agent(agent_id: str) -> dict:
    """Archive a managed agent.

    Not destructive — existing sessions keep running, but new sessions cannot
    reference the agent.
    """
    return _client.archive_agent(agent_id)


# ---- Sessions reference -----------------------------------------------------


SESSIONS_REFERENCE = """# Managed Agents — Sessions & events reference

A session is a running agent instance. It references an agent (by id — latest
version — or `{"type": "agent", "id", "version": N}` to pin) and an
environment, and maintains conversation history. Creating a session provisions
the container but does NOT start work — send a `user.message` event to begin.

## Session statuses
- `idle` — waiting for input (user message or tool confirmation). Starts here.
- `running` — actively executing.
- `rescheduling` — transient error, retrying automatically.
- `terminated` — ended due to unrecoverable error.

## User events (what you send)
- `user.message` — text input.
  `{"type": "user.message", "content": [{"type": "text", "text": "..."}]}`
- `user.interrupt` — stop the agent mid-execution. Follow with a
  `user.message` to redirect.
- `user.tool_confirmation` — approve/deny a pending tool call.
  `{"type": "user.tool_confirmation", "tool_use_id": "<event_id>",
    "result": "allow" | "deny", "deny_message": "..."}`
- `user.custom_tool_result` — return the result of a custom tool call to the
  agent. `{"type": "user.custom_tool_result", "custom_tool_use_id":
   "<event_id>", "content": [{"type": "text", "text": "<result>"}]}`
- `user.define_outcome` — rubric-graded task (research preview). See below.

## Agent / session events (what you receive via list_session_events)
- `agent.message`, `agent.thinking`
- `agent.tool_use`, `agent.tool_result` (built-in toolset)
- `agent.mcp_tool_use`, `agent.mcp_tool_result`
- `agent.custom_tool_use` — you must respond with `user.custom_tool_result`
- `session.status_running`, `session.status_idle`, `session.status_rescheduled`,
  `session.status_terminated`, `session.error`
- `session.status_idle` includes a `stop_reason`. When
  `stop_reason.type == "requires_action"`, the blocking event ids are in
  `stop_reason.event_ids` — reply with `user.tool_confirmation` or
  `user.custom_tool_result` for each.

## Mounting files and memory stores
Pass `resources` when creating the session:
- File: `{"type": "file", "file_id": "file_...", "mount_path": "/workspace/data.csv"}`
  Max 100 files per session. Mounted read-only.
- Memory store: `{"type": "memory_store", "memory_store_id": "memstore_...",
  "access": "read_write" | "read_only", "prompt": "..."}`  (research preview)
  Max 8 stores per session.

## MCP auth
If the agent references an MCP server that needs credentials, pass
`vault_ids: [...]` at session creation.

## Outcomes (research preview)
Requires the extra beta header `managed-agents-2026-04-01-research-preview`
(pass `research_preview=true` on session/event tools). After creating a
session, send a `user.define_outcome` event:
`{"type": "user.define_outcome", "description": "...",
  "rubric": {"type": "text", "content": "# rubric markdown..."}
    | {"type": "file", "file_id": "file_..."},
  "max_iterations": 5}`  (default 3, max 20)
The agent iterates until the grader returns `satisfied`, `failed`, or hits
`max_iterations`. Progress is visible on `span.outcome_evaluation_*` events.

Write rubrics as explicit, gradeable criteria (each scored independently).
Vague criteria make the grader noisy.

## Deliverables
Output files are written to `/mnt/session/outputs/` inside the container.
After the session goes idle, list them via `list_files(scope_id=<session_id>)`
and download with `download_file`.
"""


@mcp.resource("managed-agents://reference/sessions")
def sessions_reference() -> str:
    """Reference doc covering sessions, the full user/agent/session event
    vocabulary, resource mounts (files + memory stores), MCP vaults, and the
    outcomes research preview. Fetch this before creating sessions or sending
    events if you need to check event shapes or status semantics."""
    return SESSIONS_REFERENCE


RESEARCH_PREVIEW_BETA = "managed-agents-2026-04-01-research-preview"


def _rp(research_preview: bool) -> list[str] | None:
    return [RESEARCH_PREVIEW_BETA] if research_preview else None


# ---- Session tools ----------------------------------------------------------


@mcp.tool()
def create_session(
    agent_id: str,
    environment_id: str,
    agent_version: int | None = None,
    vault_ids: list[str] | None = None,
    title: str | None = None,
    resources: list[dict[str, Any]] | None = None,
    research_preview: bool = False,
) -> dict:
    """Create a session that runs an agent in an environment.

    Provisioning only — sending no events means no work happens. To start
    work, call `send_session_events` with a `user.message` event.

    Pass `agent_version` to pin the session to a specific agent version
    instead of always running latest. `vault_ids` supplies credentials for
    any MCP servers that need auth (see `list_memory_stores` to obtain IDs
    separately).

    `resources` mounts files or memory stores in the container. Each entry
    is either a file mount
    (`{"type": "file", "file_id": "file_...", "mount_path": "/workspace/x"}`)
    or a memory store mount (research preview — set `research_preview=True`):
    `{"type": "memory_store", "memory_store_id": "memstore_...",
      "access": "read_write", "prompt": "..."}`.

    Set `research_preview=True` if you plan to use outcomes or memory stores.
    See `managed-agents://reference/sessions` for the full resource and
    event shapes.
    """
    agent: Any = agent_id
    if agent_version is not None:
        agent = {"type": "agent", "id": agent_id, "version": agent_version}
    payload: dict[str, Any] = {"agent": agent, "environment_id": environment_id}
    if vault_ids:
        payload["vault_ids"] = vault_ids
    if title is not None:
        payload["title"] = title
    if resources is not None:
        payload["resources"] = resources
    return _client.create_session(payload, extra_betas=_rp(research_preview))


@mcp.tool()
def get_session(session_id: str, research_preview: bool = False) -> dict:
    """Fetch a session's current state. Includes `status`, `usage` (cumulative
    token counts), and — for outcome-oriented sessions — `outcome_evaluations`
    with per-outcome `result` values (`satisfied`, `needs_revision`,
    `max_iterations_reached`, `failed`, `interrupted`).
    """
    return _client.get_session(session_id, extra_betas=_rp(research_preview))


@mcp.tool()
def list_sessions(limit: int = 20) -> dict:
    """List sessions in the workspace."""
    return _client.list_sessions(limit=limit)


@mcp.tool()
def archive_session(session_id: str) -> dict:
    """Archive a session. Prevents new events from being sent while preserving
    history. Existing work continues to completion.
    """
    return _client.archive_session(session_id)


@mcp.tool()
def delete_session(session_id: str) -> dict:
    """Permanently delete a session, its events, and its container.

    A `running` session cannot be deleted — send a `user.interrupt` event
    first (via `send_session_events`). Agents, environments, files, and
    memory stores are independent resources and are NOT affected.
    """
    return _client.delete_session(session_id)


# ---- Session event tools ---------------------------------------------------


@mcp.tool()
def send_session_events(
    session_id: str,
    events: list[dict[str, Any]],
    research_preview: bool = False,
) -> dict:
    """Send one or more events to a session.

    This is the primary way to drive a session. Common patterns:

      - Send a user message to start or continue work:
        `[{"type": "user.message",
           "content": [{"type": "text", "text": "Analyze utils.py"}]}]`

      - Interrupt and redirect:
        `[{"type": "user.interrupt"},
          {"type": "user.message",
           "content": [{"type": "text", "text": "Focus on line 42 instead."}]}]`

      - Approve or deny a pending tool call (after a
        `session.status_idle` with `stop_reason.type == "requires_action"`):
        `[{"type": "user.tool_confirmation",
           "tool_use_id": "<event_id>", "result": "allow"}]`
        For denials, include `"deny_message": "<why>"`.

      - Return a custom tool result:
        `[{"type": "user.custom_tool_result",
           "custom_tool_use_id": "<event_id>",
           "content": [{"type": "text", "text": "<result>"}]}]`

      - Define a rubric-graded outcome (research preview — set
        `research_preview=True`):
        `[{"type": "user.define_outcome",
           "description": "Build a DCF model for Costco in .xlsx",
           "rubric": {"type": "text", "content": "<markdown rubric>"},
           "max_iterations": 5}]`

    See `managed-agents://reference/sessions` for the full event catalog.
    """
    return _client.send_session_events(
        session_id, events, extra_betas=_rp(research_preview)
    )


@mcp.tool()
def list_session_events(
    session_id: str, limit: int = 50, research_preview: bool = False
) -> dict:
    """List past events for a session, newest-first.

    Use this to poll a session's progress in place of streaming. After
    sending a user message, poll until you see a `session.status_idle`
    event — the `stop_reason` on that event tells you whether the agent is
    done (`end_turn`), waiting on a tool confirmation / custom tool result
    (`requires_action`, with blocking `event_ids`), or something else.
    """
    return _client.list_session_events(
        session_id, limit=limit, extra_betas=_rp(research_preview)
    )


# ---- File tools ------------------------------------------------------------


@mcp.tool()
def upload_file_content(
    filename: str, content: str, mime_type: str = "text/plain"
) -> dict:
    """Upload an inline text file to the Files API.

    Best for rubrics, configs, prompts, or any small text artifact the agent
    needs to reference. The returned `id` can be passed as a `file_id` when
    mounting files on a session or as an outcome rubric.
    """
    return _client.upload_file_content(filename, content, mime_type=mime_type)


@mcp.tool()
def upload_file_from_path(local_path: str) -> dict:
    """Upload a file from the local filesystem by absolute path.

    Use for binary files or content too large to pass inline. MIME type is
    guessed from the filename extension.
    """
    return _client.upload_file_from_path(local_path)


@mcp.tool()
def list_files(scope_id: str | None = None, limit: int = 50) -> dict:
    """List files in the workspace.

    Pass `scope_id=<session_id>` to list only files produced by or mounted
    in a specific session — this is how you retrieve deliverables written
    to `/mnt/session/outputs/` after the session goes idle.
    """
    return _client.list_files(scope_id=scope_id, limit=limit)


@mcp.tool()
def download_file(file_id: str, output_path: str) -> dict:
    """Download a file's contents to a local absolute path."""
    return _client.download_file(file_id, output_path)


# ---- Memory store tools (research preview) ---------------------------------


@mcp.tool()
def create_memory_store(name: str, description: str | None = None) -> dict:
    """Create a workspace-scoped memory store for persistent agent memory.

    The `description` is shown to the agent so it knows what the store
    contains — make it specific (e.g. "User preferences and project
    conventions for the Acme web app"). Memory stores are research preview
    and are attached to sessions via `resources` at session creation.
    """
    return _client.create_memory_store(name, description)


@mcp.tool()
def list_memory_stores(limit: int = 20) -> dict:
    """List memory stores in the workspace."""
    return _client.list_memory_stores(limit=limit)


@mcp.tool()
def list_memories(
    memory_store_id: str, path_prefix: str | None = None, limit: int = 50
) -> dict:
    """List memories in a store (metadata only — no content).

    `path_prefix` filters to a directory; include a trailing slash
    (`/notes/` matches `/notes/a.md` but not `/notes_backup/`).
    """
    return _client.list_memories(
        memory_store_id, path_prefix=path_prefix, limit=limit
    )


@mcp.tool()
def get_memory(memory_store_id: str, memory_id: str) -> dict:
    """Read a single memory including its full content."""
    return _client.get_memory(memory_store_id, memory_id)


@mcp.tool()
def write_memory(
    memory_store_id: str,
    path: str,
    content: str,
    only_if_missing: bool = False,
) -> dict:
    """Upsert a memory by path. If nothing exists at the path it is created;
    otherwise its content is replaced.

    Individual memories are capped at ~100 KB (≈25k tokens). Prefer many
    small focused files over a few large ones.

    Set `only_if_missing=True` to make the write a create-only guard — if a
    memory already exists at the path, the call returns
    `409 memory_precondition_failed` instead of clobbering it. Useful when
    seeding a store.
    """
    precondition = {"type": "not_exists"} if only_if_missing else None
    return _client.write_memory(
        memory_store_id, path, content, precondition=precondition
    )


@mcp.tool()
def update_memory(
    memory_store_id: str,
    memory_id: str,
    content: str | None = None,
    path: str | None = None,
    expected_content_sha256: str | None = None,
) -> dict:
    """Modify an existing memory by its `mem_...` id. You can change
    `content`, `path` (a rename), or both.

    For safe concurrent edits, pass `expected_content_sha256` — the update
    only applies if the stored hash still matches, otherwise the call
    returns `409 memory_precondition_failed`. Fetch `content_sha256` via
    `get_memory` before editing.

    Renaming onto an occupied path returns `409 conflict`.
    """
    precondition = None
    if expected_content_sha256 is not None:
        precondition = {
            "type": "content_sha256",
            "content_sha256": expected_content_sha256,
        }
    return _client.update_memory(
        memory_store_id,
        memory_id,
        content=content,
        path=path,
        precondition=precondition,
    )


@mcp.tool()
def delete_memory(memory_store_id: str, memory_id: str) -> dict:
    """Delete a memory by id. Irreversible — confirm with the user first."""
    return _client.delete_memory(memory_store_id, memory_id)


if __name__ == "__main__":
    main()
