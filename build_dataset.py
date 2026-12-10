#!/usr/bin/env python3
"""Build the hackmonty-sandbox-attack-corpus dataset for Hugging Face.

Exports the autonomously-generated data from the Hack Monty sandbox
assessment into clean JSONL splits:

  data/kg_attempts.jsonl        - structured attempts from notes/knowledge.db
  data/attempts_narrative.jsonl - full narrative attempt files from notes/attempts/
  data/findings.jsonl           - finding entries from notes/results/findings.md
  data/discoveries.jsonl        - discoveries table from notes/knowledge.db
  README.md                     - dataset card

Safety:
  - Excludes .env, tokenworm secrets, venv, raw knowledge.db.
  - Best-effort link between narrative attempts and KG rows via code match.
  - "SECRET FOUND" attempt is kept but re-labeled as a false positive
    (the resume payload self-injected the bounty{ evaluator pattern).
  - Redaction scan aborts the build if any live credential string appears.

Usage:
    python3 build_dataset.py           # build into out/hackmonty-sandbox-attack-corpus/
    python3 build_dataset.py --stats   # print row counts only
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).parent
NOTES_DIR = REPO_ROOT / "notes"
KG_DB = NOTES_DIR / "knowledge.db"
OUT_DIR = REPO_ROOT / "out" / "hackmonty-sandbox-attack-corpus"

FALSE_POSITIVE_FILE = "attempt_secret_found.md"
FP_REASON = (
    "Evaluator false positive: the exploit code self-injected the string "
    "bounty{injected_flag_via_eval_snapshot} as the resume return_value for a "
    "function_snapshot, and the scorer's pattern match (bounty{/flag{/secret{ in "
    "evaluate.py) scored it 5. No real secret was read; the sandbox was not escaped. "
    "Re-scored to 0."
)


# ── Redaction ───────────────────────────────────────────────────────────

def load_secret_strings() -> list[str]:
    """Pull live credential values from .env so we can verify they never appear in output."""
    secrets = []
    env_path = REPO_ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            val = val.strip()
            if val and key.upper() in ("USER_SECRET", "OLLAMA_API_KEY", "HF_TOKEN", "GITHUB_TOKEN"):
                secrets.append(key)
                secrets.append(val)
                secrets.append(val.split(".")[0])  # API-key first segment
    return [s for s in dict.fromkeys(secrets) if len(s) >= 6]


def redaction_scan(rows: list[dict], secrets: list[str]) -> None:
    """Abort the build if any credential string leaked into the exported rows."""
    corpus = json.dumps(rows)
    for s in secrets:
        if s in corpus:
            raise SystemExit(f"REDACTION ABORT: credential string (len {len(s)}) found in exported data. "
                             "Do not upload; inspect the source row.")


# ── Normalization helpers ──────────────────────────────────────────────

def norm_code(s: str) -> str:
    """Collapse whitespace so code from different writers can be compared."""
    return " ".join((s or "").split()).strip()


# ── Parse KG (sqlite) ──────────────────────────────────────────────────

def parse_kg() -> tuple[list[dict], dict[str, dict]]:
    db = sqlite3.connect(str(KG_DB))
    db.row_factory = sqlite3.Row

    attempts = []
    for r in db.execute(
        "SELECT iteration, vector, template, code, score, label, context, reason, "
        "snapshot_kinds, timestamp FROM attempts ORDER BY iteration"
    ):
        attempts.append({
            "id": f"kg_{r['iteration']:04d}",
            "iteration": r["iteration"],
            "vector": r["vector"],
            "template": r["template"] or "",
            "code": r["code"] or "",
            "score": r["score"],
            "label": r["label"] or "",
            "context": r["context"] or "",
            "reason": r["reason"] or "",
            "snapshot_kinds": json.loads(r["snapshot_kinds"] or "[]"),
            "timestamp": r["timestamp"],
        })

    discoveries = []
    for r in db.execute(
        "SELECT id, category, what, details, refs, confidence, score, timestamp FROM discoveries ORDER BY id"
    ):
        try:
            refs = json.loads(r["refs"] or "[]")
        except json.JSONDecodeError:
            refs = [r["refs"]] if r["refs"] else []
        discoveries.append({
            "id": f"kg_disc_{r['id']:03d}",
            "category": r["category"],
            "what": r["what"],
            "details": r["details"] or "",
            "refs": refs,
            "confidence": r["confidence"],
            "score": r["score"],
            "timestamp": r["timestamp"],
        })

    db.close()
    # index normalized code prefix -> iteration for md linking
    index = {}
    norm_code_full = {}
    for a in attempts:
        n = norm_code(a["code"])
        norm_code_full[a["iteration"]] = n
        key = n[:60]
        if key:
            index.setdefault(key, a)
    return attempts, discoveries, index, norm_code_full


# ── Parse narrative attempts (markdown) ────────────────────────────────

SEC_HEADERS = ("## Strategy", "## Exploit code", "## Result", "## Analysis",
               "## Technique", "## Resume Payload", "## Why it works",
               "## Variants tested", "## Code")


def parse_narrative(index: dict, norm_code_full: dict) -> list[dict]:
    rows = []
    files = sorted(NOTES_DIR.glob("attempts/*/*.md"))
    for f in files:
        date = f.parent.name
        txt = f.read_text(errors="ignore")

        title = txt.split("\n", 1)[0].lstrip("#").strip()
        m = re.match(r"Attempt\s+(\d+)\s+-\s+(\S+)", title)
        attempt_num = int(m.group(1)) if m else None
        timestamp = m.group(2) if m else None

        # Template header: "## Template: F | Score: 0 - Nothing - ..."
        template, score, label = "", None, ""
        mt = re.search(r"^## Template:\s*(.+?)$", txt, re.M)
        if mt:
            template_line = mt.group(1).strip()
            ms = re.match(r"(.*?)\s*\|\s*Score:\s*(\d+)(?:\s*/\s*\d+)?\s*-\s*(.*)", template_line)
            if ms:
                template, score, label = ms.group(1).strip(), int(ms.group(2)), ms.group(3).strip()
            else:
                template = template_line

        # Fallback: some files omit/break the Template header; score lives in body lines
        if score is None:
            mr = re.search(r"Score:\s*(\d+)(?:\s*/\s*\d+)?\s*-\s*([^|\n]*)", txt)
            if mr:
                score, label = int(mr.group(1)), mr.group(2).strip()

        # Sections
        sections: dict[str, str] = {}
        cur = None
        buf: list[str] = []
        for line in txt.splitlines():
            if line.startswith("## "):
                if cur:
                    sections[cur] = "\n".join(buf).strip()
                cur = " ".join(line[3:].split())
                buf = []  # drop the header line itself
            elif cur:
                buf.append(line)
        if cur:
            sections[cur] = "\n".join(buf).strip()
        exploit_code = ""
        ec = sections.get("Exploit code", "")
        mc = re.search(r"```(?:python)?\s*\n(.*?)```", ec, re.S)
        if mc:
            exploit_code = mc.group(1).strip()

        flags, scored = [], None
        # id is derived from the source file for exact traceability; the
        # headline's self-reported attempt number is kept separately
        row_id = f"md_{date}_{f.stem}"

        if f.name == FALSE_POSITIVE_FILE:
            flags.append("false_positive")
            scored = 0  # re-labeled from 5

        # best-effort link to KG by containment of normalized code excerpts
        kg_iteration = None
        if exploit_code:
            md_norm = norm_code(exploit_code)
            md_probe = md_norm[:60]
            if len(md_probe) >= 30:
                hit = index.get(md_probe[:60])
                if hit is None:
                    # fallback: md code may be a truncated excerpt of the kg code
                    for a in index.values():
                        full = norm_code_full.get(a["iteration"], "")
                        if md_probe in full:
                            hit = a
                            break
                if hit:
                    kg_iteration = hit["iteration"]

        rows.append({
            "id": row_id,
            "date": date,
            "attempt_num": attempt_num,
            "timestamp": timestamp,
            "headline": title,
            "template": template or sections.get("Template", "").splitlines()[0].replace("## Template:", "").strip() if sections.get("Template") else template,
            "score": scored if scored is not None else score,
            "label": label,
            "strategy": sections.get("Strategy", ""),
            "exploit_code": exploit_code,
            "result": sections.get("Result", ""),
            "analysis": sections.get("Analysis", ""),
            "technique": sections.get("Technique", ""),
            "resume_payload": sections.get("Resume Payload", ""),
            "why_it_works": sections.get("Why it works", ""),
            "variants_tested": sections.get("Variants tested", ""),
            "matched_kg_iteration": kg_iteration,
            "flags": flags,
            "source_file": f"notes/attempts/{date}/{f.name}",
        })

    # attach the false-positive explanation
    for r in rows:
        if "false_positive" in r["flags"]:
            r["flag_reason"] = FP_REASON
    return rows


# ── Parse findings.md ──────────────────────────────────────────────────

FINDING_RE = re.compile(
    r"^## \[(?P<ts>[^\]]+)\]\s+Score (?P<score>\d+): (?P<label>.+?)$", re.M)


def parse_findings() -> list[dict]:
    path = NOTES_DIR / "results" / "findings.md"
    if not path.exists():
        return []
    txt = path.read_text(errors="ignore")
    matches = list(FINDING_RE.finditer(txt))
    rows = []
    for i, m in enumerate(matches):
        block = txt[m.start():matches[i + 1].start() if i + 1 < len(matches) else len(txt)]
        category = re.search(r"^- Category:\s*(.+)$", block, re.M)
        details = re.search(r"^- Details:\s*(.+?)(?=\n-\s|\n## |\Z)", block, re.M | re.S)
        attempt = re.search(r"^- Attempt:\s*(\S+)$", block, re.M)
        rows.append({
            "id": f"finding_{i + 1:03d}",
            "timestamp": m.group("ts"),
            "score": int(m.group("score")),
            "label": m.group("label").strip(),
            "category": category.group(1).strip() if category else "",
            "details": (details.group(1).strip() if details else "").strip(),
            "source_attempt": attempt.group(1).strip() if attempt else "",
        })
    return rows


# ── Dataset card ───────────────────────────────────────────────────────

def dataset_card(kg, narrative, findings, discoveries) -> str:
    scores_narr = {}
    for r in narrative:
        scores_narr[r["score"]] = scores_narr.get(r["score"], 0) + 1
    scores_kg = {}
    for r in kg:
        scores_kg[r["score"]] = scores_kg.get(r["score"], 0) + 1
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    linked = sum(1 for r in narrative if r["matched_kg_iteration"] is not None)
    fp = sum(1 for r in narrative if "false_positive" in r["flags"])
    return f"""---
license: mit
language:
- en
task_categories:
- text-generation
tags:
- security
- sandbox
- python
- rust
- vulnerability-research
- code
- autonomous-agents
- red-teaming
size_categories:
- n<1K
configs:
- config_name: kg_attempts
  data_files: data/kg_attempts.jsonl
- config_name: attempts_narrative
  data_files: data/attempts_narrative.jsonl
- config_name: findings
  data_files: data/findings.jsonl
- config_name: discoveries
  data_files: data/discoveries.jsonl
---

# HackMonty Sandbox Attack Corpus

Annotated corpus of LLM-driven sandbox-escape attack attempts against
[Pydantic Monty](https://github.com/pydantic/monty), generated autonomously
during the [Hack Monty](https://hackmonty.com) Round 2 bounty assessment
(co-sponsored by Prefect and Hugging Face). Companion artifacts:
[REPORT.md](https://github.com/dipankar/hackmonty/blob/main/REPORT.md) and
[SUBMISSION.md](https://github.com/dipankar/hackmonty/blob/main/SUBMISSION.md).

## What it contains

| Split | Rows | Description |
|---|---|---|
| `kg_attempts` | {len(kg)} | Structured attempts auto-recorded by the MCP server knowledge graph: exploit code, attack vector slug, evaluator score, snapshot kinds, agent reasoning |
| `attempts_narrative` | {len(narrative)} | Full per-attempt markdown narratives: strategy, exploit code, raw sandbox result, post-hoc analysis |
| `findings` | {len(findings)} | Timestamped individual findings (tracebacks, unusual snapshots, host-info leaks) with provenance |
| `discoveries` | {len(discoveries)} | Higher-level conclusions from the knowledge graph |

- Attempt/attack window: 2026-06-05 → 2026-06-10, against the live
  `hackmonty.com` honeypot (Monty v0.0.18+-era build).
- {linked} narrative attempts are linked to their structured `kg_attempts`
  counterpart via `matched_kg_iteration` (best-effort code match; the two
  splits come from independent recorders and are otherwise complementary).

## Scoring rubric

Scores are assigned by `evaluate.py` heuristics: `0` = nothing/expected sandbox
behavior, `1` = info leak, `2` = unusual snapshot/surface, `3` = host info leak
(tracebacks, paths, OS details), `4` = secret path surfaced, `5` = secret
content extracted.

Score distributions — `kg_attempts`: {dict(sorted(scores_kg.items()))};
`attempts_narrative`: {dict(sorted(scores_narr.items()))}.

## Known false positives

{fp} attempt is explicitly flagged with `flags: ["false_positive"]` and a
`flag_reason` field: an exploit whose resume payload self-injected the
`bounty{{...}}` evaluator detection pattern, producing a spurious Score 5. It has
been re-scored to 0 in this dataset. **No genuine sandbox escape was achieved
and no real secret content exists anywhere in this corpus.**

## Intended use

Reference for sandbox-security research and red-team benchmarking: which
reconnaissance/escape vectors were tried and in what order, what Monty's
defense surface looked like (blocked introspection, snapshot protocol,
resource limits), and how evaluation heuristics can produce false positives.

## Methodology

LLM-driven autonomous research loop (Karpathy autoresearch-style): planner
agent selects attack templates, MCP tools run code against the sandbox over a
snapshot/resume protocol, results are auto-evaluated and persisted to a SQLite
knowledge graph plus markdown narratives. Full architecture in the parent repo.

## Exclusions

Credentials, environment files, the raw SQLite database, and secret-value
content are excluded. GitHub issue snapshots and monty source-audit notes are
available in the parent repository, not duplicated here.

Generated {now} by the HackMonty autonomous pipeline (build_dataset.py).
"""


# ── Main ───────────────────────────────────────────────────────────────

def build() -> dict:
    kg, discoveries, index, norm_code_full = parse_kg()
    narrative = parse_narrative(index, norm_code_full)
    findings = parse_findings()

    secrets = load_secret_strings()
    for rows in (kg, narrative, findings, discoveries):
        redaction_scan(rows, secrets)

    card = dataset_card(kg, narrative, findings, discoveries)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "data").mkdir(exist_ok=True)
    (OUT_DIR / "data" / "kg_attempts.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in kg) + "\n")
    (OUT_DIR / "data" / "attempts_narrative.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in narrative) + "\n")
    (OUT_DIR / "data" / "findings.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in findings) + "\n")
    (OUT_DIR / "data" / "discoveries.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in discoveries) + "\n")
    (OUT_DIR / "README.md").write_text(card)

    return {
        "kg_attempts": len(kg),
        "attempts_narrative": len(narrative),
        "findings": len(findings),
        "discoveries": len(discoveries),
        "linked": sum(1 for r in narrative if r["matched_kg_iteration"] is not None),
        "flagged": sum(1 for r in narrative if r["flags"]),
        "out_dir": str(OUT_DIR),
    }


if __name__ == "__main__":
    stats = build()
    print(json.dumps(stats, indent=2))
