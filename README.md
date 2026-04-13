# 🐾 SanClaw

Personal AI Assistant for Termux / Android

---

## What is SanClaw?

SanClaw is a lightweight CLI AI assistant built for Termux on Android. It supports both online (Groq API) and offline (llama.cpp) AI models, with persistent memory, session management, tool execution, and git integration — all from your terminal.

---

## File Structure

```
~/sanclaw/
├── sanclaw.py      ← Entry point & chat loop
├── memory.py       ← Database, sessions, search, summarization
├── tools.py        ← Tool execution & dispatcher
├── config.py       ← Config loader & color constants
├── prompts.py      ← System prompt
├── config.json     ← Your settings & API keys (auto-created)
├── history.db      ← SQLite chat database (auto-created)
└── install.sh      ← Installer script
```

---

## Installation

### Prerequisites

```bash
pkg install python git
pip install requests
```

### Setup

```bash
mkdir ~/sanclaw && cd ~/sanclaw
# Copy all .py files here
chmod +x install.sh && ./install.sh
```

Then edit your API key:

```bash
nano ~/sanclaw/config.json
```

Set your Groq key (free at [console.groq.com](https://console.groq.com)):

```json
{
  "api_keys": {
    "groq": "gsk_YOUR_KEY_HERE"
  }
}
```

---

## Usage

```bash
sanclaw-groq     # Online mode — Groq API
sanclaw-local    # Offline mode — llama.cpp
```

For local mode, start the llama.cpp server first:

```bash
~/llama.cpp/build/bin/llama-server \
  -m /path/to/model.gguf \
  --port 8080 -ngl 0
```

---

## Commands

| Command | Description |
|---|---|
| `/help` | Show all commands |
| `/sessions` | List saved sessions |
| `/resume <id>` | Resume a previous session |
| `/new [name]` | Start a new session |
| `/delete <id>` | Delete a session |
| `/deleteall` | Delete all sessions and history |
| `/recall <query>` | Search chat history (FTS + keyword) |
| `/clear` | Clear current context (history kept) |
| `/cd <path>` | Change working directory |
| `/pwd` | Show current directory |
| `/git-setup` | Configure git authentication |
| `/config` | Show config and database paths |
| `/exit` | Exit SanClaw |

---

## Tools (Agent Capabilities)

SanClaw executes tools silently — no preamble, no explanation unless you ask.

| Tool | What it does |
|---|---|
| `bash` | Run any shell command |
| `read_file` | Read a file |
| `write_file` | Create or overwrite a file |
| `edit_file` | Find and replace text in a file |
| `list_dir` | List directory contents |
| `git_status` | Show git status |
| `git_diff` | Show unstaged changes |
| `git_log` | Recent commit log |
| `git_add` | Stage files |
| `git_commit` | Commit staged changes |
| `git_push` | Push to remote |
| `git_pull` | Pull from remote |
| `git_clone` | Clone a repository |
| `git_branch` | List branches |
| `git_checkout` | Switch or create branch |

Destructive operations (`rm`, `git push`, `git reset`, etc.) always prompt for confirmation.

---

## Memory System

### Sessions
Every conversation is a session. Sessions are saved automatically and can be resumed at any time with `/resume <id>`.

### Rolling Summarization
When a session exceeds 30 messages, older messages are automatically summarized via Groq and stored. The last 10 messages are always kept verbatim. This keeps context sharp without losing important history.

### Search
`/recall <query>` uses SQLite full-text search (FTS5) with automatic fallback to keyword (`LIKE`) search if FTS returns nothing.

---

## Configuration Reference

```json
{
  "api_keys": {
    "groq": "gsk_..."
  },
  "models": {
    "online": "llama-3.3-70b-versatile",
    "local_server": "http://localhost:8080/v1/chat/completions",
    "local_binary": "~/llama.cpp/build/bin/llama-server",
    "local_model": "/path/to/model.gguf"
  },
  "memory": {
    "max_context_messages": 40,
    "db_path": "~/sanclaw/history.db",
    "summarize_after": 30,
    "summary_keep_recent": 10
  },
  "tools": {
    "confirm_destructive": true
  }
}
```

---

## Development Phases

| Phase | Status | Description |
|---|---|---|
| Phase 1 — MVP | ✅ Done | Chat, bash, file ops, git tools, streaming |
| Phase 2 — Memory | ✅ Done | Sessions, FTS search, rolling summarization, delete |
| Phase 3 — Advanced Tools | 🔜 Next | Web search, code sandbox, env management |
| Phase 4 — Advanced Features | 🔜 Planned | Skills system, sub-agents, multi-model, voice |

---

## Troubleshooting

**`sanclaw-groq` not found**
```bash
source ~/.bashrc
```

**Groq API error**
Check your key in `~/sanclaw/config.json`. Get a free key at console.groq.com.

**Local model won't connect**
Make sure llama.cpp server is running on port 8080 before launching `sanclaw-local`.

**Database issues**
```bash
rm ~/sanclaw/history.db   # wipes all history
```

---

*SanClaw — built for Termux, designed to stay out of your way.*
