# Hack Monty — Autonomous Sandbox Security Assessment

[![License](https://img.shields.io/github/license/dipankar/hackmonty)](LICENSE)

An LLM-driven autonomous hacking loop targeting [Pydantic's $10,000 Hack Monty bounty](https://hackmonty.com). Built on the [autoresearch](https://github.com/karpathy/autoresearch) pattern, evolved through four versions to XBOW-style parallel swarms and finally to an MCP-agent architecture.

📦 **Research data**: the full corpus of 1,036 annotated attack attempts is published on Hugging Face — [`dipankarsarkar/hackmonty-sandbox-attack-corpus`](https://huggingface.co/datasets/dipankarsarkar/hackmonty-sandbox-attack-corpus) ([dataset card](https://huggingface.co/datasets/dipankarsarkar/hackmonty-sandbox-attack-corpus/blob/main/README.md#hackmonty-sandbox-attack-corpus)).

## Architecture

```
                    ┌──────────────────────────────────────┐
                    │   Agent harness (LLM loop)           │
                    │                                       │
                    │  Provider: ollama_native              │
                    │  Skills: 4 role-focused SKILL.md      │
                    │  Sandbox: bwrap + network             │
                    │                                       │
                    │         MCP Client (stdio)             │
                    └───────────────┬──────────────────────┘
                                    │
                    ┌───────────────▼──────────────────────┐
                    │    hackmonty_mcp_server.py            │
                    │    bounded MCP boundary tools         │
                    │    (run, evaluate, KG, state)         │
                    └───────────────┬──────────────────────┘
                                    │
                    ┌───────────────▼──────────────────────┐
                    │  hackmonty.com    Ollama Cloud       │
                    │  GitHub Issues    Filesystem (notes) │
                    └──────────────────────────────────────┘
```

## Quick Start

### Agent loop launcher
```bash
# Requires: ollama daemon running (ollama serve)
# Cloud models work transparently — no pull needed
export USER_SECRET=your-passphrase

./run.sh            # 500 iterations
./run.sh 20         # 20 iterations (test)
./run.sh -i         # interactive REPL
```

### Autonomous loop demo
```bash
uv run python run.py         # 500 iterations
uv run python run.py 20      # 20 iterations
```

### MCP server (SSE remote mode)
```bash
uv run python -B hackmonty_mcp_server.py --sse --port 8765
```

## Public dataset

The generated research data is published as a Hugging Face dataset with a full dataset card (background, methodology, schemas, scoring rubric, and known caveats):

| Split | Rows | Contents |
|---|---|---|
| `kg_attempts` | 297 | Structured attempts: exploit code, attack vector, score, snapshot kinds, agent reasoning |
| `attempts_narrative` | 681 | Narrative attempts: strategy, exploit code, raw result, post-hoc analysis |
| `findings` | 57 | Individual findings (tracebacks, unusual snapshots, file reads) with provenance |
| `discoveries` | 1 | Higher-level knowledge-graph conclusions |

```python
from datasets import load_dataset
kg = load_dataset("dipankarsarkar/hackmonty-sandbox-attack-corpus", "kg_attempts", split="train")
```

Regenerate locally with `python3 build_dataset.py` — it includes a redaction scan that aborts the build if any credential string ever appears in the output.

## Results

- **750+** exploit attempts across 4 orchestrator versions
- **0** sandbox escapes found
- **1 latent unsafe bug** found: `heap_read_boxed` provenance mismatch
- **43 unsafe blocks** audited, **9 GHSA advisories** reviewed, **6 CPython divergences** documented
- **Full report**: [REPORT.md](REPORT.md) | **Bounty submission**: [SUBMISSION.md](SUBMISSION.md)
- **MCP documentation**: [MCP.md](MCP.md)
- **Public dataset**: [dipankarsarkar/hackmonty-sandbox-attack-corpus](https://huggingface.co/datasets/dipankarsarkar/hackmonty-sandbox-attack-corpus) — 297 KG attempts + 681 narrative attempts + 57 findings, with known false positives explicitly labeled

## Files

| File | Purpose |
|------|---------|
| `run.sh` | Agent-loop launcher |
| `run.py` | Autonomous loop demo (sync + async runs) |
| `hackmonty_mcp_server.py` | MCP server — bounded sandbox, KG, and state tools |
| `orchestrator.py` | V3 async swarm (standalone, no MCP) |
| `skills/` | 4 SKILL.md files (orchestrator, bandit-master, analyst, coder) |
| `program.md` | Agent instructions + attack template documentation |
| `agent.py` | LLM driver (minimax + deepseek-v4-flash for V3) |
| `bandit.py` | UCB1 bandit selection |
| `evaluate.py` | 0-5 scoring + context enrichment |
| `hackmonty_client.py` | hackmonty.com API client (sync + async) |
| `fuzz_snapshots.py` | Snapshot protocol fuzzer (44 tests) |
| `source_scanner.py` | Monty Rust source static analysis |
| `REPORT.md` | 12-section paper-level security assessment |
| `SUBMISSION.md` | Bounty submission (unsafe provenance bug) |
| `MCP.md` | MCP server documentation |
| `build_dataset.py` | Export generated data to the Hugging Face dataset (JSONL + dataset card, redaction-scanned) |

## License

MIT — See [LICENSE](LICENSE)
