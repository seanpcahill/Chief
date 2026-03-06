# Chief of Staff

A personal AI chief of staff built on Claude Code.

Connects to Gmail and Google Calendar. Knows my priorities, relationships, and how I think.
Handles triage, drafting, scheduling, and research — so I focus on what matters.

Built by Sean Cahill. Adapted from [mimurchison/claude-chief-of-staff](https://github.com/mimurchison/claude-chief-of-staff).

---

## What It Does

- **Morning briefing** (`/gm`) — calendar, tasks, signals before opening the inbox
- **Inbox triage** (`/triage`) — prioritized email with draft responses
- **Task management** (`/my-tasks`) — tasks with execution, not just tracking
- **Send email** — drafts and sends via Gmail with explicit approval gate

---

## Stack

- Claude Code (primary interface)
- Gmail MCP + `mail.py` (email send capability)
- Google Calendar MCP
- Python, `goals.yaml`, `my-tasks.yaml`

---

## Setup

```bash
git clone <repo>
cd Chief
pip install -r requirements.txt
python mail.py auth   # one-time Gmail OAuth
claude
```

See `docs/setup-guide.md` for full walkthrough.

---

Private repo. Not for distribution.
