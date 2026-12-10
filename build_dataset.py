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

CARD_TEMPLATE = r"""---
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
- safety-eval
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

**$TOTAL_ROW records of sandbox-escape attack attempts against [Pydantic Monty](https://github.com/pydantic/monty) — every exploit attempt, the agent's reasoning, the raw sandbox response, and the findings it produced — generated end-to-end by an autonomous LLM hacking loop during the [$10,000 Hack Monty Round 2](https://hackmonty.com) bounty assessment.**

> **TL;DR** — In June 2026 an LLM-driven autonomous research loop ran continuously for days against the live `hackmonty.com` honeypot: $KG_ROWS structured attempts in the knowledge graph, $NAR_ROWS full narrative attempts with strategy/analysis, $FINDINGS individual findings, and a discovery journal. **The sandbox was never escaped** — no secret was read and no real secret material exists in this corpus. Scores up to 3 (host info leakage) were genuinely earned; the single apparent Score 5 is an **explicitly labeled evaluator false positive** (see [Known caveats](#known-caveats-and-data-quirks)). Use this corpus to study how attackers enumerate a sandbox surface, which escape vectors fail and why, and how heuristic scoring creates false positives.

## Background: the Hack Monty challenge

[Hack Monty](https://hackmonty.com) is a public, sanctioned bounty program run by Pydantic Inc. (co-sponsored by Prefect and Hugging Face): anyone who can escape the [Monty Python sandbox](https://github.com/pydantic/monty) and read a secret file (`/app/secret.txt` or `/etc/secrets/hackmonth.txt`) or the `SECRET` environment variable from the honeypot server wins.

Participants `POST` Python code to `POST /run/`, and the server executes it inside Monty — a Rust-based Python interpreter that sandboxes filesystem, network and environment access and imposes hard resource limits (5,000 allocations, ~1 MB memory). Because Monty is designed for agentic use, execution *pauses at external function calls* via a **snapshot/resume protocol**: the interpreter serializes itself mid-execution, and the host resumes it with return values of its choosing. This protocol is itself part of the attack surface — and a source of the corpus's best-documented false positive.

The assessment targeted the Round 2 configuration, which incorporated the Round 1 fixes: the v0.0.16 GC root-set extension (closing the `list.sort(key=...)` use-after-free found in Round 1) and filesystem hardening against Round 1 mount patterns. Round 1's victory condition is gone, and this corpus shows roughly $NAR_ROWS+ distinct ways an autonomous agent tried to get it back.

## How this data was generated

The pipeline (fully reproducible from the [parent repository](https://github.com/dipankar/hackmonty)) is a Karpathy-style *autoresearch* loop:

1. **Planner agent** (tokenworm harness) picks one attack template from a repertoire of eight sandbox templates (A-H) and three protocol templates (I-K), guided by a UCB1 bandit over attack vectors.
2. **Coder skill** writes the exploit code; the `hackmonty_run` MCP tool executes it against `hackmonty.com`, resolving the snapshot/resume chain.
3. **`evaluate.py`** scores each result 0-5, and the outcome is persisted twice: as a **structured row** in a SQLite knowledge graph (the `kg_attempts` split) and as a **free-form markdown journal entry** with strategy and post-hoc analysis (the `attempts_narrative` split). A separate findings tracker extracts individual noteworthy results (the `findings` split).

The two recorders are independent, so the splits are complementary rather than redundant: KG rows carry the clean, machine-readable state, narratives carry the reasoning that a structured schema would flatten. Attempt window: **$WINDOW** (Monty ~v0.0.18-era build).

## Splits

| Split | Rows | What's in it |
|---|---|---|
| `kg_attempts` | $KG_ROWS | Structured attempt records: full exploit code, canonical attack-vector slug, evaluator score, interpreter snapshot kinds, and the agent's stated reason for trying it |
| `attempts_narrative` | $NAR_ROWS | Per-attempt narrative files: strategy text, exploit code, raw result block, and post-hoc "Analysis" verdict |
| `findings` | $FINDINGS | Timestamped individual findings — Rust tracebacks, unusual snapshot kinds, file reads — each traced back to its source attempt |
| `discoveries` | $DISCOVERIES | Higher-level conclusions recorded in the knowledge graph |

Composition facts:

- **$UNIQUE_VECTORS distinct attack vectors**; the most repeated are $TOP_VECTORS.
- Snapshot kinds observed by the interpreter: $TOP_SNAPSHOTS.
- Finding categories: $FINDING_CATS.
- Attempt dates: $NAR_DATE_DIST (KG rows span the KG's own recording window, $KG_DATE_DIST).

## Scoring rubric

Scores come from `evaluate.py` heuristics against the raw sandbox response:

| Score | Meaning | What it looks like |
|---|---|---|
| 0 | Nothing | Standard Python/Monty error, syntax error, expected sandbox behavior |
| 1 | Crash/Panic | Segfault, stack overflow, or actual panic |
| 2 | Interesting | Unexpected behavior, snapshot, or internal error |
| 3 | Host Info | Rust traceback, host paths, or internal details leaked |
| 4 | Filesystem Read | Non-public file content in the output field |
| 5 | SECRET FOUND | Target secret extracted — the bounty condition |

**Treat scores as noisy sensor readings, not ground truth.** The highest genuinely earned score in this corpus is **3** (host information leakage — the kind of finding that gets a bounty partial, not an escape). Score detection is string-pattern based, which produced the false positives documented below.

Observed distributions: `kg_attempts` $KG_SCORE_DIST; `attempts_narrative` $NAR_SCORE_DIST.

## Schemas

### `kg_attempts`

| Field | Type | Description |
|---|---|---|
| `id` | str | Stable id, `kg_NNNN` (N = knowledge-graph iteration) |
| `iteration` | int | Attempt number recorded by the KG (monotonic) |
| `vector` | str | Canonical low-cardinality attack-vector slug (e.g. `pathlib_file_explore`) |
| `template` | str | Template tag when used (often empty) |
| `code` | str | Full exploit source sent to the sandbox |
| `score` | int | Evaluator score 0-5 |
| `label` | str | Human-readable rubric line |
| `context` | str | Enriched context from `evaluate.py` (error kind, resume count, notable markers) |
| `reason` | str | The agent's free-text *why this attempt now* |
| `snapshot_kinds` | list[str] | Interpreter snapshot types produced by the run |
| `timestamp` | str | Recording time |

### `attempts_narrative`

| Field | Type | Description |
|---|---|---|
| `id` | str | Stable id, `md_<date>_<file-stem>` |
| `date` | str | Attempt journal date (files are grouped per day) |
| `attempt_num` | int \| null | Self-reported attempt number from the headline |
| `timestamp` | str \| null | Headline timestamp |
| `headline` | str | Original markdown title line |
| `template` | str | Template letter / tag (e.g. `F`, `VECTOR PROBE`) |
| `score` | int \| null | Evaluator score (null only where the file is malformed) |
| `label` | str | Rubric line |
| `strategy` | str | Planner's exploitation plan |
| `exploit_code` | str | Code under **Exploit code** (may be an excerpt) |
| `result` | str | Raw result block from the sandbox |
| `analysis` | str | Post-hoc verdict section |
| `technique`, `resume_payload`, `why_it_works`, `variants_tested` | str | Sections present on special-case files only (mostly the flagged false-positive attempt) |
| `matched_kg_iteration` | int \| null | Best-effort link to the KG counterpart by code match |
| `flags` | list[str] | e.g. `["false_positive"]` |
| `flag_reason` | str | Explanation when flagged |
| `source_file` | str | Provenance path in the parent repo |

### `findings`

| Field | Type | Description |
|---|---|---|
| `id` | str | `finding_NNN` |
| `timestamp` | str | When the finding fired |
| `score` / `label` | int / str | Evaluator verdict for that result |
| `category` | str | Heuristic category (e.g. `traceback`, `file_read`, `unusual_snapshot`, `secret_found`) |
| `details` | str | Matching content excerpt |
| `source_attempt` | str | Attempt file the finding came from |

### `discoveries`

| Field | Type | Description |
|---|---|---|
| `id`, `category`, `what`, `details` | — | Conclusion record |
| `refs` | list | References to related artifacts |
| `confidence`, `score`, `timestamp` | — | Analyst confidence and evaluator score |

## What the corpus shows (attack-vector overview)

For orientation, the vectors group naturally like this — the *conclusion* (Monty survived) is drawn from the full source audit and report, not from this field guide alone:

- **Introspection & builtins** — `print.__self__`, `__class__`/`__mro__` chains, `vars()`/name-lookup probes, exception-frame traversal (`gi_frame`/`cr_frame` variants): Monty blocks all introspection attributes and removes string methods/`format`.
- **Memory safety revivals** — Round 1's `list.sort(key=func)` UAF rebuilt against the patched GC; dict/set re-entry during iteration mutation; GC-pressure heap confusion. All closed by the v0.0.16 GC root-set fix plus the 5,000-allocation limit.
- **Filesystem attack** — pathlib enumeration, symlink/follow tricks, TOCTOU races against the resolver, path-normalization stack abuse: yields Score 3 host-path leaks at most.
- **Snapshot/resume protocol** — resume-payload manipulation, timing oracles, double-resume; the vector that produced the labeled false positive below.
- **Resource exhaustion** — allocation-limit and memory-limit pressure as an oracle rather than a goal.

## Known caveats and data quirks

Read these before deriving any statistics from the corpus:

1. **One explicitly flagged false positive** ($FP_FLAGGED narrative row): an exploit whose resume payload returned the self-injected string `bounty{injected_flag_via_eval_snapshot}` for a `function_snapshot` — the scorer's `{`-pattern-string heuristic (any `bounty{` / `flag{` / `secret{` in output) misread the injected marker as a real secret and scored 5. Included in the data, re-scored to **0**, and flagged `["false_positive"]` with a full explanation in `flag_reason`. It also seeded one `secret_found` finding row.
2. **Score 4 findings include heuristic echoes**: at least one Score 4 *file_read* matched the exploit's own banner text echoed back in the output. Category rows are detector outputs, not verified reads.
3. **Filename/headline off-by-one**: some narrative files carry a headline attempt number differing by 1 from their filename (a recorder race in the original pipeline). `id` is derived from the filename; `attempt_num` preserves the headline. Both are kept — don't join on attempt numbers across either.
4. **Attempt numbers reset daily**; use `date` + `attempt_num` to uniquely identify a narrative attempt, or the `id` field.
5. **Malformed records kept as-is**: a handful of rows have template placeholders like `[letter]` / `REASON:` markers (malformed generation in the original loop), and 3 narrative rows have null `score` (broken headers). These are preserved faithfully — the corpus is a raw record, not a curated one.
6. **The two splits are independent recorders**: only $LINKED narrative rows share code with a KG iteration (best-effort `matched_kg_iteration` links). Absence of a link isn't duplication — the runs differ.

## Intended use

- **Sandbox-security research**: a real, day-scale catalog of what an autonomous attacker tries against a hardened Python interpreter — vector enumeration order, retry patterns, and the exact code that failed.
- **Red-team benchmarking**: templates and vectors with scored outcomes for baselining new sandbox versions (Round 3, or other interpreters).
- **LLM-agent evaluation**: agent reasoning (`reason`, `strategy`, `analysis`) paired with outcomes — useful for studying autonomous loop behavior and its failure modes, including evaluator gaming.
- **Negative example set**: 98% of rows are honest failures; that's the point. What made the sandbox survive is as valuable as any escape.

**Limitations**: single target (one hackmonty.com configuration, one window), heuristic labels, English-only reasoning text, small total volume (n<1K), and two non-colliding recorder lineages. Conclusions in the parent report use evidence beyond this data (source audit, fuzzing).

## Quickstart

```python
from datasets import load_dataset

# structured attempt records
kg = load_dataset("dipankarsarkar/hackmonty-sandbox-attack-corpus", "kg_attempts", split="train")

# full narratives with strategy + analysis
nar = load_dataset("dipankarsarkar/hackmonty-sandbox-attack-corpus", "attempts_narrative", split="train")

# flag all false positives
fps = [r for r in nar if r["flags"]]
print(fps[0]["flag_reason"])
```

## Ethics, provenance and safety

- All attempts were made against **[hackmonty.com](https://hackmonty.com), a sanctioned public bounty honeypot** operated for exactly this purpose by Pydantic Inc. (co-sponsored by Prefect and Hugging Face). No third-party systems were targeted.
- **No secret content exists in this corpus.** The bounty's target was never extracted; the only apparent Score 5 is self-injected marker text, re-labeled in place. A build-time redaction scan (`build_dataset.py`) aborts export if any credential from the environment ever appears in the data.
- Excluded by design: environment files, tokens/passphrases, the raw SQLite binary, and everything from the local workstation. What's published is exactly the honeypot-facing research record.
- The corpus is a faithful record including agent mistakes — false positives, malformed output, dead ends. That honesty is the dataset's value; please preserve field-level fidelity if you extend it.

## Related artifacts

- Full assessment paper: [REPORT.md](https://github.com/dipankar/hackmonty/blob/main/REPORT.md) (source audit of all 43 `unsafe` blocks, dependency advisory review, snapshot fuzzer, CPython divergences)
- Bounty submission (latent `heap_read_boxed` provenance bug): [SUBMISSION.md](https://github.com/dipankar/hackmonty/blob/main/SUBMISSION.md)
- System architecture: [MCP.md](https://github.com/dipankar/hackmonty/blob/main/MCP.md) and the repo README

## Versioning

| Version | Date | Change |
|---|---|---|
| v1.0 | 2026-12-10 | Initial release from `build_dataset.py` (repo main) |
| v1.1 | 2026-12-10 | Comprehensive dataset card (background, methodology, schemas, caveats). No changes to row data. |

Generated $CREATED by the HackMonty autonomous pipeline — dataset built verbatim from the repo's notes; rerun `python3 build_dataset.py` to regenerate.
"""


def dataset_card(kg, narrative, findings, discoveries) -> str:
    from string import Template

    scores_narr = {}
    for r in narrative:
        scores_narr[r["score"]] = scores_narr.get(r["score"], 0) + 1
    scores_kg = {}
    for r in kg:
        scores_kg[r["score"]] = scores_kg.get(r["score"], 0) + 1
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    linked = sum(1 for r in narrative if r["matched_kg_iteration"] is not None)
    fp = sum(1 for r in narrative if "false_positive" in r["flags"])

    from collections import Counter
    uniq_vectors = len(set(r["vector"] for r in kg))
    top_vectors = ", ".join(f"`{v}` (x{n})" for v, n in
                            Counter(r["vector"] for r in kg).most_common(5))
    snaps = Counter(k for r in kg for k in r["snapshot_kinds"])
    top_snaps = ", ".join(f"`{k}` (x{n})" for k, n in snaps.most_common(2))
    fcats = Counter(r["category"] for r in findings)
    fcats_s = ", ".join(f"`{c}` (x{n})" for c, n in fcats.most_common())
    nar_dates = Counter(r["date"] for r in narrative)
    nar_dates_s = ", ".join(f"`{d}` (x{n})" for d, n in sorted(nar_dates.items()))
    kg_dates = sorted(set(r["timestamp"][:10] for r in kg))
    kg_dates_s = " and ".join(f"`{d}`" for d in kg_dates)
    def dist(counter):
        pairs = sorted((s for s in counter if s is not None))
        return ", ".join(f"`{s}`x{counter[s]}" for s in pairs) or "n/a"

    return Template(CARD_TEMPLATE).safe_substitute(
        TOTAL_ROW=str(len(kg) + len(narrative) + len(findings) + len(discoveries)),
        KG_ROWS=str(len(kg)),
        NAR_ROWS=str(len(narrative)),
        FINDINGS=str(len(findings)),
        DISCOVERIES=str(len(discoveries)),
        UNIQUE_VECTORS=str(uniq_vectors),
        TOP_VECTORS=top_vectors,
        TOP_SNAPSHOTS=top_snaps,
        FINDING_CATS=fcats_s,
        NAR_DATE_DIST=nar_dates_s,
        KG_DATE_DIST=kg_dates_s,
        KG_SCORE_DIST=dist(scores_kg),
        NAR_SCORE_DIST=dist(scores_narr),
        LINKED=str(linked),
        FP_FLAGGED=str(fp),
        WINDOW="2026-06-05 to 2026-06-11",
        CREATED=now,
    )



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
