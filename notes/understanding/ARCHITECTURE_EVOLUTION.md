# Architecture Evolution Report

## Version 1: Direct Python (June 3-4)
- Single Python script calling hackmonty.com API directly
- Manual attempt management via markdown files
- Hand-written exploit code per template
- 667 attempts, all score 0
- Key limitation: no automated loop, no learning, no research integration

## Version 2: Bandit-Driven Swarm (June 5)
- UCB1 bandit for template exploration/exploitation
- Dual-model swarm: minimax-m3 (analyst) + kimi-k2.6 (coder)
- Template rotation through A-K attack vectors
- Re-validation (3x run to confirm scores)
- Key limitation: bandit only selects from dead templates, no web research

## Version 3: Tokenworm MCP Harness (June 6 - V4)
- **tokenworm**: Zig-based agent harness with MCP support
  - Agent loop with LLM provider abstraction
  - Tool system: read, write, edit, bash, grep, glob
  - Sub-agent system: orchestrator spawns analyst, coder, bandit-master
  - Skills loader from markdown frontmatter
- **hackmonty_mcp_server.py**: 16 MCP tools bridging tokenworm ↔ sandbox
  - hackmonty_run, hackmonty_evaluate, hackmonty_revalidate
  - bandit_select/update/novelty/kill/summary
  - attempt_save, state_read/write, program_read, notes_history
  - findings_read, source_scan, github_issues
- **Communication**: stdio JSON-RPC between tokenworm and MCP server
- Key limitation: MCP tools were file-based, no structured knowledge

## Version 4: SQLite Knowledge Graph (June 8)
- **Removed**: bandit_select/update/novelty/kill/summary (all template scores = 0)
- **Removed**: notes_history, findings_read (replaced by SQLite queries)
- **Added**: 6 kg_* MCP tools backed by SQLite
  - kg_discover, kg_dashboard, kg_dead_vectors, kg_recent, kg_query, kg_bootstrap
- **Added**: knowledge-keeper sub-agent for periodic analysis
- **Added**: web_search + web_fetch tools (Ollama API)
- **Added**: knowledge tool in tokenworm (file-based, later deprecated)
- **Auto-record**: hackmonty_run and attempt_save auto-save to SQLite
- **Reason tracking**: every attempt has a `reason` field
- **Migration**: 679 attempts + 64 discoveries imported from 3 date directories

## Version 4.1: Infrastructure Hardening (June 8)
- **HTTP timeout**: 120s SIGALRM on all LLM API calls (prevents freezes)
- **Compaction fix**: rewritten as clean rebuild (was double-free bug)
- **Thread safety**: c_allocator for parallel executor, spinlock for MCP transport
- **Memory**: McpManager key freeing, glob path freeing, deinit nullification
- **Sub-agent recursion**: enable_subagents guard + registry-based tool exclusion
- **Web tools serialization**: sequential execution to avoid TLS corruption

## Current Architecture

```
tokenworm (Zig CLI)
├── Agent (run loop, tool execution)
│   ├── Provider (ollama_native / OpenAI-compatible)
│   ├── Conversation (messages, compaction)
│   └── Thread Pool (parallel tool execution)
├── Tools
│   ├── read, write, edit, bash, grep, glob
│   ├── web_search, web_fetch (Ollama API)
│   └── knowledge (file-based, optional)
├── Skills
│   ├── orchestrator (main loop)
│   ├── analyst (CVE research)
│   ├── coder (exploit generation)
│   └── knowledge-keeper (KG analysis)
└── MCP Client
    └── hackmonty_mcp_server.py (17 tools)
        ├── Execution: hackmonty_run, evaluate, revalidate, syntax_check
        ├── State: attempt_save, state_read, state_write, program_read
        ├── Research: github_issues, source_scan
        └── Knowledge Graph: kg_discover, kg_dashboard, kg_dead_vectors, kg_recent, kg_query, kg_bootstrap
```

## Data Flow

```
Orchestrator (LLM)
  → web_search/fetch → research CVEs
  → kg_dashboard → check dead vectors
  → hackmonty_run(code, reason) → sandbox result + auto-record to SQLite
  → hackmonty_evaluate → score 0-5
  → kg_discover → record findings
  → attempt_save → markdown file + SQLite
  → state_write → resume state
```
