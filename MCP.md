# MCP Server - Hack Monty Boundary Tools

`hackmonty_mcp_server.py` exposes the boundary between tokenworm and the
Hack Monty assessment target. Tools are intentionally bounded by default so
long-running sessions do not keep full histories, code blobs, or large query
results in the agent conversation.

## Modes

### Stdio

Used by tokenworm via `tokenworm/config.json`:

```bash
uv run python -B hackmonty_mcp_server.py
```

### SSE

Useful for remote/manual clients:

```bash
uv run python -B hackmonty_mcp_server.py --sse --port 8765
```

## Tool Groups

### Execution

| Tool | Purpose |
|------|---------|
| `hackmonty_run` | Run sandbox code, follow snapshot/resume, auto-record to KG |
| `hackmonty_evaluate` | Score a bounded run result |
| `hackmonty_revalidate` | Re-run promising code 3 times |
| `hackmonty_syntax_check` | Compile-check Python before running |

### State And Artifacts

| Tool | Purpose |
|------|---------|
| `attempt_save` | Save human-readable attempt markdown |
| `state_read` | Read resume state |
| `state_write` | Write resume state |
| `program_read` | Read attack program docs; use sparingly |
| `source_scan` | Read source audit JSON |
| `github_issues` | Fetch and snapshot upstream issue leads |

### Knowledge Graph

| Tool | Purpose |
|------|---------|
| `kg_dashboard` | Bounded summary of vector status and recent attempts |
| `kg_dead_vectors` | Bounded list of dead vectors |
| `kg_recent` | Recent attempts; code excluded by default |
| `kg_attempt_detail` | Bounded detail for one attempt by id |
| `kg_query` | Bounded read-only SQL query |
| `kg_discover` | Record a discovery |
| `kg_bootstrap` | One-time legacy import; do not use in normal loops |

## Long-Running Guidance

- Start with `kg_dashboard(vector_limit=35, recent_limit=10)`.
- Use `kg_attempt_detail(id)` only when a specific prior attempt matters.
- Do not call `program_read`, `source_scan`, or broad `kg_query` every loop.
- Keep vectors low-cardinality so dead-vector grouping remains useful.
