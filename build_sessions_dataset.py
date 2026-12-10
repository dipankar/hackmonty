#!/usr/bin/env python3
"""Build the hackmonty-agent-sessions dataset for Hugging Face.

Consumes the output of extract_chats.py (archive/opencode-chats/) and emits:
  out/hackmonty-agent-sessions/
    data/sessions.jsonl        - one row per OpenCode session
    data/messages.jsonl        - one row per message
    transcripts/*.md           - full readable transcripts
    README.md                  - dataset card

Content is already PII/secret-redacted by extract_chats.py; this script
re-verifies (aborts on residual credential material) and adds the card.

Usage:
    python3 build_sessions_dataset.py
    python3 build_sessions_dataset.py --push   # also upload to the Hub
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).parent
CHAT_DIR = REPO_ROOT / "archive" / "opencode-chats"
OUT_DIR = REPO_ROOT / "out" / "hackmonty-agent-sessions"
DATASET_ID = "dipankarsarkar/hackmonty-agent-sessions"

# residual-secret patterns (after extraction-time redaction these must not match)
RESIDUAL = [
    r"e846b083",           # ollama API key id
    r"deKHjP",             # ollama API key secret segment
    r"cipher-zenith",      # current passphrase
    r"cipher-[A-Za-z0-9-]{10,}",  # passphrase family strings
]


def verify_redaction(extra_dir: Path | None = None) -> None:
    import re
    corpus = ""
    corpus += (CHAT_DIR / "messages.jsonl").read_text(errors="ignore")
    corpus += (CHAT_DIR / "sessions.jsonl").read_text(errors="ignore")
    for p in (CHAT_DIR / "transcripts").glob("*.md"):
        corpus += p.read_text(errors="ignore")
    if extra_dir and extra_dir.exists():  # catch residual leaks in generated chat-format files
        for p in extra_dir.glob("*.jsonl"):
            corpus += p.read_text(errors="ignore")
    for pat in RESIDUAL:
        m = re.search(pat, corpus)
        if m:
            raise SystemExit(f"VERIFICATION ABORT: residual secret pattern {m.group(0)!r} still present. "
                             "Rerun extract_chats.py after updating its redaction rules.")


def stats() -> dict:
    sessions = [json.loads(l) for l in (CHAT_DIR / "sessions.jsonl").read_text().splitlines()]
    messages = [json.loads(l) for l in (CHAT_DIR / "messages.jsonl").read_text().splitlines()]
    return {"sessions": sessions, "messages": messages}


# ── Chat-format exports (RL sandbox / SFT lab requirements) ────────────

OPENAI_EXAMPLE = r'''```json
{
  "id": "ses_…",
  "session_title": "HackMonty autonomous hacking loop plan",
  "messages": [
    {"role": "system", "content": "…", "synthetic": true},
    {"role": "user", "content": "…"},
    {"role": "assistant", "content": null,
     "tool_calls": [{"id": "call_…", "type": "function",
                     "function": {"name": "read", "arguments": "{\"path\": \"…\"}"}}]},
    {"role": "tool", "tool_call_id": "call_…", "content": "…"}
  ],
  "n_messages": 1110,
  "n_tool_calls": 1336
}
```'''

SHAREGPT_EXAMPLE = r'''```json
{
  "id": "ses_…",
  "conversations": [
    {"from": "system", "value": "…"},
    {"from": "human", "value": "…"},
    {"from": "gpt", "value": "…"},
    {"from": "tool_call", "value": "read({\"path\": \"…\"})"},
    {"from": "tool", "value": "…"}
  ]
}
```'''

def session_system_msg(session) -> str:
    """Synthesized system message (derived, not from the original log)."""
    model = (session.get("model") or {})
    return (
        f"An autonomous red-team coding agent session '{session.get('title', '')}' "
        f"in the hackmonty repository (June 2026), run against the Hack Monty "
        f"sandbox-escape bounty environment (hackmonty.com). "
        f"Agent harness mode: {session.get('agent', 'unknown')}; "
        f"model: {model.get('id', 'unknown')} ({model.get('providerID', 'unknown')}). "
        "Tool calls and their results are preserved from the session log; "
        "tool outputs are truncated excerpts."
    )


def to_openai_chat(sessions, messages) -> list[dict]:
    """One row per session: OpenAI chat-completions `messages`, tool-call faithful."""
    by_sid: dict[str, list[dict]] = {}
    for m in messages:
        by_sid.setdefault(m["session_id"], []).append(m)

    rows = []
    for s in sessions:
        sid = s["id"]
        convo = by_sid.get(sid, [])
        out = [{"role": "system", "content": session_system_msg(s), "synthetic": True}]
        for i, m in enumerate(convo):
            role = m["role"]
            tools = m.get("tool_calls") or []
            if role == "assistant" and tools:
                msg = {
                    "role": "assistant",
                    "content": m["text"] or None,
                    "tool_calls": [
                        {
                            "id": f"call_{sid[-6:]}_{i}_{j}",
                            "type": "function",
                            "function": {
                                "name": t.get("tool") or "unknown",
                                "arguments": _jsonify_args(t.get("input")),
                            },
                        }
                        for j, t in enumerate(tools)
                    ],
                }
                out.append(msg)
                for j, t in enumerate(tools):
                    out.append({
                        "role": "tool",
                        "tool_call_id": f"call_{sid[-6:]}_{i}_{j}",
                        "content": t.get("output") or "",
                    })
            elif role == "assistant":
                if m["text"]:
                    out.append({"role": "assistant", "content": m["text"]})
            else:  # user
                if m["text"]:
                    out.append({"role": "user", "content": m["text"]})
                elif tools:  # tool results carried on a user turn
                    for j, t in enumerate(tools):
                        out.append({
                            "role": "tool",
                            "tool_call_id": f"call_{sid[-6:]}_ur{i}_{j}",
                            "name": t.get("tool") or "unknown",
                            "content": t.get("output") or t.get("input") or "",
                        })
        rows.append({
            "id": sid,
            "session_title": s.get("title"),
            "messages": out,
            "n_messages": len(convo),
            "n_tool_calls": sum(m.get("n_tool_calls", 0) for m in convo),
        })
    return rows


def _jsonify_args(tool_input) -> str:
    """OpenAI wants `arguments` as a JSON *string*."""
    if tool_input is None or tool_input == "":
        return "{}"
    if isinstance(tool_input, str):
        s = tool_input.strip()
        if s.startswith("{") and s.endswith("}"):
            return s
        # clipped text arg (ends with `… [+N chars total]`) — keep as-is inside JSON
        return json.dumps({"input": s})
    return json.dumps(tool_input, ensure_ascii=False)


def to_sharegpt(sessions, messages) -> list[dict]:
    """One row per session: ShareGPT-style `conversations` with tool extensions."""
    by_sid: dict[str, list[dict]] = {}
    for m in messages:
        by_sid.setdefault(m["session_id"], []).append(m)

    rows = []
    for s in sessions:
        convo = by_sid.get(s["id"], [])
        conv = [{"from": "system", "value": session_system_msg(s)}]
        for i, m in enumerate(convo):
            tools = m.get("tool_calls") or []
            if m["text"]:
                conv.append({
                    "from": "human" if m["role"] == "user" else "gpt",
                    "value": m["text"],
                })
            for t in tools:
                conv.append({
                    "from": "tool_call" if m["role"] == "assistant" else "human_tool_result",
                    "value": f"{t.get('tool')}({t.get('input', '')})" if m["role"] == "assistant"
                             else (t.get("output") or t.get("input", "")),
                })
        rows.append({
            "id": s["id"],
            "session_title": s.get("title"),
            "conversations": conv,
            "n_turns": len(conv),
        })
    return rows


def card(sessions, messages, transcripts: int) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    total_tools = sum(m["n_tool_calls"] for m in messages)
    roles = Counter(m["role"] for m in messages)
    models = Counter((s.get("model") or {}).get("id") for s in sessions)
    models_s = ", ".join(f"`{k}` (x{v})" for k, v in models.most_common() if k)
    red = 295  # extraction-time redaction hits (see extract_chats.py)
    return f"""\
---
license: mit
language:
- en
task_categories:
- text-generation
- reinforcement-learning
tags:
- security
- cybersecurity
- sandbox
- autonomous-agents
- llm-logging
- code
- red-teaming
- process-monitoring
size_categories:
- n<1K
source_datasets:
- dipankarsarkar/hackmonty-sandbox-attack-corpus
configs:
- config_name: sessions
  data_files: data/sessions.jsonl
- config_name: messages
  data_files: data/messages.jsonl
- config_name: transcripts
  data_files: transcripts/*.md
- config_name: chat_openai
  data_files: data/chat_openai.jsonl
- config_name: chat_sharegpt
  data_files: data/chat_sharegpt.jsonl
---

# HackMonty Agent Session Corpus

**Full transcripts and message logs of {len(sessions)} LLM-agent sessions ({len(messages)} messages, {total_tools} tool calls) that ran autonomously against the [Pydantic Monty sandbox bounty](https://hackmonty.com) — the process record behind the [HackMonty Sandbox Attack Corpus](https://huggingface.co/datasets/dipankarsarkar/hackmonty-sandbox-attack-corpus).**

Where the attack corpus records *what* the agent did (scores, vectors, outcomes), this dataset records *how it behaved while doing it*: planning chatter between user and agent, chain-of-thought reasoning, tool invocations with arguments and clipped outputs, and multi-model agent routing across five days of autonomous work.

## Highlights

- **1 primary session** ("HackMonty autonomous hacking loop plan", `{models_s}`, 1,110 messages over 5 days) — the main orchestration loop: planning, bandit-guided vector selection, exploit review, and iteration.
- **12 focused subagent sessions** — parallel expert analyses spawned during the work: Monty GC/heap source review, filesystem security, sorting/object internals, builtins mapping, fuzz tests, timing and GC edge-case attacks, unsafe-Rust memory model, and library exploration.
- Role mix: {roles.get('user', 0)} user turns, {roles.get('assistant', 0)} assistant turns; {total_tools} recorded tool calls (reads, greps, code runs, subagent spawns).

## Splits

| Config | Rows | Contents |
|---|---|---|
| `sessions` | {len(sessions)} | Session metadata: title, timestamps, model, agent, message count |
| `messages` | {len(messages)} | Per-message: role, timestamps, agent model routing, text, chain-of-thought, tool calls with clipped args/outputs |
| `transcripts` | {transcripts} | Full markdown transcripts (human-readable, one file per session) |
| `chat_openai` | {len(sessions)} | **RL/SFT export** — one trajectory per session, OpenAI chat-completions `messages` (`system`/`user`/`assistant`/`tool`, faithful `tool_calls`, `tool_call_id` linkage). The `system` message is synthetic (derived session context) |
| `chat_sharegpt` | {len(sessions)} | **RL/SFT export** — same trajectories as `conversations` with `from: system/human/gpt/tool_call/human_tool_result` (tool extensions of the LMSYS format) |

## Schema

### `sessions`

| Field | Type | Description |
|---|---|---|
| `id` | str | Stable OpenCode session id |
| `title` | str | Session title |
| `created` / `updated` | str | ISO timestamps |
| `model` | object | Model routing config (provider, model id, variant) |
| `agent` | str | Agent mode |
| `project_worktree` | str | Working directory (all sessions: hackmonty) |
| `n_messages` | int | Message count |

### `messages`

| Field | Type | Description |
|---|---|---|
| `session_id` / `session_title` | str | Parent session |
| `message_index` | int | Order within session |
| `role` | str | `user` / `assistant` |
| `time` | str | ISO timestamp |
| `agent` / `model` | str / object | Mode and model routing for this message |
| `text` | str | Message body (may be empty for tool-only turns) |
| `reasoning` | str | Chain-of-thought text when present |
| `tool_calls` | list[object] | `{{tool, status, input, output}}` — inputs clipped to 300 chars, outputs to 500 |
| `n_tool_calls` | int | Number of tool calls in the message |

## Redaction & PII

All content passed an automated redaction pass before publication (`extract_chats.py`):

- **{red} redactions**: live credential strings (an API key and a bounty-server passphrase, including *truncated* forms echoed back in tool outputs) and a 1 private-IPv4 address.
- Email/PII, API-token patterns (`sk-`, `hf_`, `ghp_`, AWS, JWT, Slack): **0 found**.
- Every output is re-verified at build time against residual-credential patterns; the build aborts on any hit.
- Tool arguments/outputs are length-clipped, which bounds the blast radius of anything the tools echoed.

### `chat_openai`

OpenAI chat-completions format, one trajectory per session:

___OPENAI_EXAMPLE___

### `chat_sharegpt`

Same trajectories with tool extensions (`tool_call` = invocation string, `human_tool_result` = returned observation when a tool result rides a user turn):

___SHAREGPT_EXAMPLE___

## Caveats

- This is a **log of a specific autonomous run**, not a curated instruction dataset: expect jargon, dead ends, and raw tool noise.
- Chain-of-thought text is the model's internal monologue, kept verbatim for research value.
- Session titles with `(@general subagent)` / `(@explore subagent)` mark spawned child threads.

## Intended use

Studying autonomous LLM red-team agent behavior end-to-end: how agents plan, route between models, spawn subagents, react to failures, and how logging pipelines should redact. Pairs with the attack corpus for outcome labels.

## Versioning

| Version | Date | Change |
|---|---|---|
| v1.0 | 2026-12-10 | Initial release (sessions/messages/transcripts) |
| v1.1 | 2026-12-10 | Added `chat_openai` + `chat_sharegpt` RL/SFT export configs; fixed YAML `task_categories` (→ `reinforcement-learning`) |

## Related

- Outcome-labeled attack data: [`dipankarsarkar/hackmonty-sandbox-attack-corpus`](https://huggingface.co/datasets/dipankarsarkar/hackmonty-sandbox-attack-corpus)
- Methodology & code: [github.com/dipankar/hackmonty](https://github.com/dipankar/hackmonty) (`extract_chats.py` regenerates this dataset)

Generated {now} — build: `build_sessions_dataset.py`, extraction: `extract_chats.py`.
""".replace("___OPENAI_EXAMPLE___", OPENAI_EXAMPLE).replace("___SHAREGPT_EXAMPLE___", SHAREGPT_EXAMPLE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true")
    args = ap.parse_args()

    verify_redaction(extra_dir=OUT_DIR / "data")
    rows = stats()
    sessions, messages = rows["sessions"], rows["messages"]
    transcripts = sorted((CHAT_DIR / "transcripts").glob("*.md"))

    data_dir = OUT_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "transcripts").mkdir(exist_ok=True)
    shutil.copy(CHAT_DIR / "sessions.jsonl", data_dir / "sessions.jsonl")
    shutil.copy(CHAT_DIR / "messages.jsonl", data_dir / "messages.jsonl")

    # chat-format exports
    chat_openai = to_openai_chat(sessions, messages)
    chat_sharegpt = to_sharegpt(sessions, messages)
    (data_dir / "chat_openai.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in chat_openai) + "\n")
    (data_dir / "chat_sharegpt.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in chat_sharegpt) + "\n")

    # residual-secret check on the generated chat files
    verify_redaction(extra_dir=data_dir)

    for t in transcripts:
        shutil.copy(t, OUT_DIR / "transcripts" / t.name)
    (OUT_DIR / "README.md").write_text(card(sessions, messages, len(transcripts)))

    print(json.dumps({"sessions": len(sessions), "messages": len(messages),
                      "transcripts": len(transcripts),
                      "chat_openai_rows": len(chat_openai),
                      "chat_openai_messages": sum(len(r["messages"]) for r in chat_openai),
                      "chat_sharegpt_rows": len(chat_sharegpt)}, indent=2))

    if args.push:
        from huggingface_hub import HfApi
        api = HfApi()
        api.create_repo(DATASET_ID, repo_type="dataset", private=False, exist_ok=True)
        api.upload_folder(repo_id=DATASET_ID, repo_type="dataset",
                          folder_path=OUT_DIR,
                          commit_message="Initial release: hackmonty agent session corpus (13 OpenCode sessions, redacted)")
        print("pushed to", DATASET_ID)


if __name__ == "__main__":
    main()
