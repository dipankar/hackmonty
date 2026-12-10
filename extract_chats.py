#!/usr/bin/env python3
"""Extract hackmonty-related OpenCode sessions into readable transcripts + JSONL.

Source: ~/.local/share/opencode/opencode.db — sessions belonging to the
hackmonty project worktree (or run from its directory).

Outputs (default archive/opencode-chats/):
  transcripts/<date>_<slug>.md   - human-readable conversation transcripts
  sessions.jsonl                 - one row per session (metadata)
  messages.jsonl                 - one row per message (text/reasoning/tools)

Every output passes a redaction pass (credential strings from .env, plus
PII/token heuristics) and the script prints a scan report.

Usage:
    python3 extract_chats.py
    python3 extract_chats.py --out /tmp/opencode/chats
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
OPENCODE_DB = HOME / ".local/share/opencode/opencode.db"
REPO_ROOT = Path(__file__).parent
HACKMONTY_DIR = str(REPO_ROOT)

MAX_TOOL_INPUT = 300
MAX_TOOL_OUTPUT = 500
MAX_REASONING = 400


# ── Redaction ───────────────────────────────────────────────────────────

PII_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PII_KEY = re.compile(r"""
    (?:
        sk-[A-Za-z0-9_-]{10,}            |   # openai-style
        hf_[A-Za-z0-9]{20,}              |   # hugging face
        ghp_[A-Za-z0-9]{20,}             |   # github pat
        github_pat_[A-Za-z0-9_]{20,}     |   # github fine-grained
        AKIA[0-9A-Z]{16}                 |   # aws
        xox[baprs]-[A-Za-z0-9-]{10,}     |   # slack
        eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}  |  # JWT
        -----BEGIN [A-Z ]*PRIVATE KEY----[\s\S]{20,}?----END [A-Z ]* PRIVATE KEY----
    )
""", re.X)
PII_IPV4 = re.compile(r"\b(?:(?:10|127)\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b")


def load_redactions() -> list[tuple[str, str]]:
    """(needle, replacement) pairs built from live credential material."""
    pairs: list[(str, str)] = []
    env = REPO_ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            val = val.strip()
            if val and key.upper() in ("USER_SECRET", "OLLAMA_API_KEY", "HF_TOKEN", "GITHUB_TOKEN"):
                pairs.append((val, f"[REDACTED-{key.upper()}]"))
                if "." in val and key.upper() == "OLLAMA_API_KEY":
                    seg = val.split(".")[0]
                    if len(seg) >= 6:
                        pairs.append((seg, "[REDACTED-OLLAMA-API-KEY-ID]"))
    return [(n, r) for n, r in dict(pairs).items()]


def build_redact_rules(pairs: list[tuple[str, str]]):
    """Compile regex rules that also catch truncated/partial credential forms:
    any run starting with the first 6 chars of a credential, plus the
    `cipher-...-...` passphrase family."""
    rules: list[tuple[re.Pattern, str]] = [
        (re.compile(r"cipher-[A-Za-z0-9-]{6,48}"), "[REDACTED-PASSPHRASE-STRING]"),
    ]
    for needle, repl in pairs:
        if len(needle) >= 6:
            head = re.escape(needle[:6])
            rules.append((re.compile(rf"{head}[^\s\"']{{0,200}}"), repl))
    return rules


def redact_text(text: str, rules: list[tuple[re.Pattern, str]]) -> tuple[str, int]:
    hits = 0
    for rx, repl in rules:
        text, n = rx.subn(repl, text)
        hits += n
    return text, hits


# ── helpers ─────────────────────────────────────────────────────────────

def slugify(title: str) -> str:
    t = unicodedata.normalize("NFKD", title or "session")
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:60] or "session"


def clip(s, n: int) -> str:
    s = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False) if s is not None else ""
    s = s.strip()
    return s if len(s) <= n else s[:n] + f" … [+{len(s)} chars total]"


def ts(ms):
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


# ── Extraction ──────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO_ROOT / "archive" / "opencode-chats"))
    args = ap.parse_args()
    out_dir = Path(args.out)
    (out_dir / "transcripts").mkdir(parents=True, exist_ok=True)

    pairs = load_redactions()
    rules = build_redact_rules(pairs)
    redaction_counts: Counter = Counter()
    pii_scan_counts: Counter = Counter()

    db = sqlite3.connect(f"file:{OPENCODE_DB}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row

    sessions = db.execute(
        "SELECT * FROM session WHERE project_id = "
        "(SELECT id FROM project WHERE worktree = ?) OR directory LIKE ? "
        "ORDER BY time_created",
        (HACKMONTY_DIR, f"%{HACKMONTY_DIR}%"),
    ).fetchall()

    sessions_rows, messages_rows = [], []

    for s in sessions:
        sid = s["id"]
        created = s["time_created"]
        msgs = db.execute(
            "SELECT id, time_created, data FROM message WHERE session_id = ? "
            "ORDER BY time_created, id", (sid,)).fetchall()

        # session record
        model_used = None
        sessions_rows.append({
            "id": sid,
            "title": s["title"],
            "created": ts(created),
            "updated": ts(s["time_updated"]),
            "model": (json.loads(s["model"]) if s["model"] else None),
            "agent": s["agent"],
            "project_worktree": HACKMONTY_DIR,
            "n_messages": len(msgs),
        })

        # transcript header
        tlines = [
            f"# {s['title'] or sid}",
            "",
            "- **Source**: OpenCode (opencode.db, hackmonty project)",
            f"- **Session**: `{sid}`",
            f"- **Created**: {ts(created)}  |  **Updated**: {ts(s['time_updated'])}",
            f"- **Model**: `{s['model']}` | **Agent**: `{s['agent']}`",
            f"- **Messages**: {len(msgs)}",
            "",
            "---",
            "",
        ]

        for idx, m in enumerate(msgs):
            md = json.loads(m["data"])
            role = md.get("role", "?")
            model_info = json.dumps(md.get("model")) if md.get("model") else None
            if md.get("model") and role == "assistant":
                model_used = md["model"].get("modelID", model_used)

            # collect parts
            text_parts, reasoning_parts, tools = [], [], []
            for p in db.execute(
                "SELECT data FROM part WHERE message_id = ? ORDER BY time_created, id",
                (m["id"],),
            ):
                pd = json.loads(p["data"])
                ptype = pd.get("type")
                if ptype == "text" and pd.get("text"):
                    text_parts.append(pd["text"])
                elif ptype == "reasoning" and pd.get("text"):
                    reasoning_parts.append(pd["text"])
                elif ptype == "tool":
                    state = pd.get("state") or {}
                    tools.append({
                        "tool": pd.get("tool"),
                        "status": state.get("status"),
                        "input": clip(state.get("input"), MAX_TOOL_INPUT),
                        "output": clip(state.get("output"), MAX_TOOL_OUTPUT),
                    })

            full_text = "\n\n".join(text_parts)
            full_reasoning = "\n".join(reasoning_parts)

            messages_rows.append({
                "session_id": sid,
                "session_title": s["title"],
                "message_index": idx,
                "role": role,
                "time": ts(m["time_created"]),
                "agent": md.get("agent"),
                "model": md.get("model"),
                "text": full_text,
                "reasoning": full_reasoning,
                "tool_calls": tools,
                "n_tool_calls": len(tools),
            })

            # transcript
            header = f"## [{role.upper()}] · {ts(m['time_created'])}"
            if md.get("agent") or model_info:
                header += f" · {md.get('agent', '')}" + (f" ({model_info})" if model_info else "")
            tlines += [header, ""]
            if full_text:
                tlines += [full_text, ""]
            if full_reasoning:
                tlines += [f"> **reasoning**: {clip(full_reasoning, MAX_REASONING)}", ""]
            for t in tools:
                tlines += [
                    f"🔧 **tool: {t['tool']}** ({t['status']})",
                    f"   - in: `{t['input']}`" if t['input'] else "   - in: (none)",
                    f"   - out: `{t['output']}`" if t['output'] else "   - out: (empty)",
                    "",
                ]
            tlines += ["---", ""]

        transcript = "\n".join(tlines)

        # redact + PII scan
        transcript, hits = redact_text(transcript, rules)
        if hits:
            redaction_counts["regex_rule_hits"] += hits
        # API-key-style tokens
        found_keys = PII_KEY.findall(transcript)
        if found_keys:
            pii_scan_counts["api_key_pattern"] += len(found_keys)
            transcript = PII_KEY.sub("[REDACTED-KEY]", transcript)
        # emails
        found_emails = PII_EMAIL.findall(transcript)
        if found_emails:
            pii_scan_counts["email"] += len(found_emails)
            transcript = PII_EMAIL.sub("[REDACTED-EMAIL]", transcript)
        # private/internal IPv4
        found_ips = PII_IPV4.findall(transcript)
        if found_ips:
            pii_scan_counts["private_ipv4"] += len(found_ips)
            transcript = PII_IPV4.sub("[REDACTED-PRIVATE-IP]", transcript)

        fname = f"{datetime.fromtimestamp((created or 0)/1000).strftime('%Y-%m-%d')}_{slugify(s['title'])}_{sid.split('_')[-1][:8]}.md"
        (out_dir / "transcripts" / fname).write_text(transcript)

        # apply same redaction to structured rows for this session
        for row in messages_rows:
            if row["session_id"] != sid:
                continue
            for field in ("text", "reasoning"):
                txt = row[field]
                if not txt:
                    continue
                txt, n = redact_text(txt, rules)
                redaction_counts["regex_rule_hits"] += n
                txt = PII_KEY.sub("[REDACTED-KEY]", txt)
                txt = PII_EMAIL.sub("[REDACTED-EMAIL]", txt)
                txt = PII_IPV4.sub("[REDACTED-PRIVATE-IP]", txt)
                row[field] = txt
            for t in row["tool_calls"]:
                for k in ("input", "output"):
                    v = t.get(k)
                    if not v:
                        continue
                    v, n = redact_text(v, rules)
                    redaction_counts["regex_rule_hits"] += n
                    v = PII_KEY.sub("[REDACTED-KEY]", v)
                    v = PII_EMAIL.sub("[REDACTED-EMAIL]", v)
                    v = PII_IPV4.sub("[REDACTED-PRIVATE-IP]", v)
                    t[k] = v

    db.close()

    (out_dir / "sessions.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in sessions_rows) + "\n")
    (out_dir / "messages.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in messages_rows) + "\n")

    print(json.dumps({
        "sessions": len(sessions_rows),
        "messages": len(messages_rows),
        "total_tool_calls": sum(r["n_tool_calls"] for r in messages_rows),
        "redaction_summary": dict(redaction_counts) or {"clean": "no credential strings present"},
        "pii_scan_summary": dict(pii_scan_counts) or {"clean": "no PII patterns found"},
        "roles": dict(Counter(r["role"] for r in messages_rows)),
    }, indent=2))
    print("out:", out_dir)


if __name__ == "__main__":
    main()
