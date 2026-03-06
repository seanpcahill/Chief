"""
reviewer.py — Morning Briefing Reviewer Harness

Runs the /gm briefing, then passes it through a reviewer agent that checks
it against a quality rubric. Retries up to MAX_RETRIES times if it fails.

Usage:
    python reviewer.py

Requirements:
    pip install anthropic pyyaml
    ANTHROPIC_API_KEY must be set as an environment variable.
"""

import os
import sys
import json
import yaml

# Force UTF-8 output on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from datetime import datetime, date
from pathlib import Path
from dotenv import load_dotenv
from anthropic import Anthropic
load_dotenv(Path(__file__).parent / ".env")

# ── Config ──────────────────────────────────────────────────────────────────

MAX_RETRIES = 2
MODEL = "claude-sonnet-4-6"
REPO_ROOT = Path(__file__).parent

client = Anthropic()


def _first_text_block_text(content: list) -> str:
    """Return the first TextBlock's text. Skips ThinkingBlock etc."""
    for block in content:
        if getattr(block, "type", None) == "text":
            return block.text
    raise ValueError("No text block in response")


# ── Load context files ───────────────────────────────────────────────────────

def load_file(path: Path) -> str:
    """Load a file, returning empty string if it doesn't exist."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"[File not found: {path}]"


def load_context() -> dict:
    """Load all repo context the builder agent needs."""
    return {
        "claude_md": load_file(REPO_ROOT / "CLAUDE.md"),
        "goals": load_file(REPO_ROOT / "goals.yaml"),
        "tasks": load_file(REPO_ROOT / "my-tasks.yaml"),
        "gm_command": load_file(REPO_ROOT / ".claude" / "commands" / "gm.md"),
    }


# ── Reviewer rubric ──────────────────────────────────────────────────────────

REVIEWER_RUBRIC = """
You are a quality reviewer for an AI chief-of-staff morning briefing.

Your job is to evaluate the briefing strictly against this rubric. Be a tough
but fair reviewer — the goal is a briefing that is genuinely useful, not just
formally complete.

## Rubric (all criteria must pass)

### Structure
1. CALENDAR section present with at least one entry (or explicit "no meetings today")
2. TASKS section present with DUE TODAY, OVERDUE, and APPROACHING subsections
3. GOALS section present with progress commentary on at least one goal
4. FOCUS RECOMMENDATION present with at least 2 prioritized items

### Quality
5. Focus recommendation is SPECIFIC — it references actual tasks, goals, or
   meetings by name. Reject vague items like "work on your top priority."
6. Goal commentary is SPECIFIC — it mentions a specific goal by name and
   either confirms on-track status or flags a stall. Not generic.
7. No hallucinated data — every claim about meetings, tasks, or goals must
   be traceable to the source data provided. Flag if something looks invented.
8. Urgency is correctly surfaced — any overdue tasks or stalled goals must
   appear in the briefing. Silence on these is a failure.

### Brevity
9. The briefing fits on one screen (approximately 400 words or fewer).
   If it's too long, that's a failure.

## Output format

Respond ONLY with a JSON object. No preamble, no explanation outside the JSON.

{
  "verdict": "PASS" | "FAIL",
  "score": <integer 1-9, number of criteria passed>,
  "failed_criteria": [<list of criterion numbers that failed>],
  "failure_summary": "<one sentence: what specifically failed and why>",
  "repair_instruction": "<one sentence: exact instruction to fix the failure — be specific>"
}

If verdict is PASS, failed_criteria should be [] and failure_summary/repair_instruction
can be empty strings.
"""


# ── Builder agent ─────────────────────────────────────────────────────────────

def run_builder(context: dict, repair_instruction: str = "") -> str:
    """
    Call the builder agent to generate the morning briefing.

    On retry, repair_instruction is appended so the agent knows what to fix.
    """
    today = date.today().strftime("%A, %B %d, %Y")
    now = datetime.now().strftime("%H:%M")

    repair_note = ""
    if repair_instruction:
        repair_note = f"""
## ⚠ Revision Required

A previous version of this briefing failed quality review. Fix this specific issue:

> {repair_instruction}

Do not change anything else — just fix the issue above.
"""

    prompt = f"""
You are running the morning briefing for Sean (NightHawk).

Today is {today}. Current time: {now} EST.

## Source Data

### CLAUDE.md (operating principles)
{context['claude_md']}

### goals.yaml
{context['goals']}

### my-tasks.yaml
{context['tasks']}

## Instructions
{context['gm_command']}

IMPORTANT: You do not have live access to Gmail or Google Calendar in this
run. For the CALENDAR section, note "Live calendar unavailable — run /gm
in Claude Code for live data." For URGENT inbox items, note the same.
Focus on tasks, goals, and focus recommendation — those you can do fully.
{repair_note}

Generate the morning briefing now.
"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}],
    )

    return _first_text_block_text(response.content)


# ── Reviewer agent ────────────────────────────────────────────────────────────

def run_reviewer(briefing: str, context: dict) -> dict:
    """
    Call the reviewer agent to evaluate the briefing.
    Returns the parsed JSON verdict.
    """
    today = date.today().strftime("%A, %B %d, %Y")

    prompt = f"""
Today is {today}.

## Source data the briefing was generated from:

### goals.yaml
{context['goals']}

### my-tasks.yaml
{context['tasks']}

## Briefing to evaluate:

{briefing}

## Your task:
{REVIEWER_RUBRIC}
"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = _first_text_block_text(response.content).strip()

    # Strip markdown code fences if the model wraps in ```json
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    return json.loads(raw)


# ── Main loop ─────────────────────────────────────────────────────────────────

def run():
    print("=" * 60)
    print("  Chief of Staff — Morning Briefing (Reviewed)")
    print(f"  {datetime.now().strftime('%A, %B %d, %Y  %H:%M EST')}")
    print("=" * 60)
    print()

    context = load_context()
    repair_instruction = ""
    briefing = ""

    for attempt in range(1, MAX_RETRIES + 2):  # attempts 1, 2, 3
        if attempt == 1:
            print(">> Generating briefing...")
        else:
            print(f">> Regenerating briefing (attempt {attempt})...")
            print(f"  Fix: {repair_instruction}")

        briefing = run_builder(context, repair_instruction)

        print(">> Running quality review...")
        verdict = run_reviewer(briefing, context)

        passed = verdict.get("score", 0)
        total = 9
        status = verdict.get("verdict", "FAIL")

        print(f"  Score: {passed}/{total}  |  Verdict: {status}")

        if status == "PASS":
            print()
            break

        # Failed — prepare for retry
        repair_instruction = verdict.get("repair_instruction", "Fix the quality issues.")
        failed = verdict.get("failed_criteria", [])
        summary = verdict.get("failure_summary", "")
        print(f"  Failed criteria: {failed}")
        print(f"  Issue: {summary}")

        if attempt == MAX_RETRIES + 1:
            print()
            print("[WARN] Max retries reached. Showing best available briefing.")
            print()
            break

        print()

    # Print final briefing
    print("-" * 60)
    print(briefing)
    print("-" * 60)

    # Print final verdict metadata
    print()
    if verdict.get("verdict") == "PASS":
        print(f"[PASS] Quality check passed ({verdict.get('score', 0)}/9 criteria)")
    else:
        print(f"[WARN] Quality check did not fully pass ({verdict.get('score', 0)}/9 criteria)")
        if verdict.get("failure_summary"):
            print(f"  Remaining issue: {verdict['failure_summary']}")


if __name__ == "__main__":
    run()
