#!/usr/bin/env python3
"""
SanClaw — Personal AI Assistant for Termux
Usage:
  sanclaw-groq   → Online mode (Groq API)
  sanclaw-local  → Offline mode (llama.cpp)
"""

import sys
import os
import json
import datetime
import requests

from config  import CONFIG, C, cprint
from prompts import SYSTEM_PROMPT
from memory  import (
    init_db, new_session, get_session_by_id, list_sessions,
    delete_session, delete_all_sessions,
    save_message, get_context_with_summary, search_messages
)
from tools import parse_tool_calls, strip_tool_calls, dispatch_tool, tool_git_setup

# ─────────────────────────────────────────────
# API STREAMING
# ─────────────────────────────────────────────

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

def stream_groq(messages):
    api_key = CONFIG["api_keys"]["groq"]
    if not api_key or api_key.startswith("YOUR_"):
        cprint(C.RED, "❌ Groq API key not set. Edit ~/sanclaw/config.json")
        return None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": CONFIG["models"]["online"],
        "messages": messages,
        "stream": True,
        "temperature": 0.7,
        "max_tokens": 4096
    }
    try:
        resp = requests.post(GROQ_API_URL, headers=headers, json=payload, stream=True, timeout=60)
        resp.raise_for_status()
        full = ""
        for line in resp.iter_lines():
            if not line:
                continue
            line = line.decode("utf-8")
            if line.startswith("data: "):
                data = line[6:]
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content", "")
                    if delta:
                        print(delta, end="", flush=True)
                        full += delta
                except json.JSONDecodeError:
                    pass
        print()
        return full
    except requests.exceptions.ConnectionError:
        cprint(C.RED, "\n❌ No internet connection.")
    except requests.exceptions.HTTPError as e:
        cprint(C.RED, f"\n❌ API error: {e}")
    except Exception as e:
        cprint(C.RED, f"\n❌ {e}")
    return None

def stream_local(messages):
    url = CONFIG["models"]["local_server"]
    payload = {
        "model": "local",
        "messages": messages,
        "stream": True,
        "temperature": 0.7,
        "max_tokens": 2048
    }
    try:
        resp = requests.post(url, json=payload, stream=True, timeout=120)
        resp.raise_for_status()
        full = ""
        for line in resp.iter_lines():
            if not line:
                continue
            line = line.decode("utf-8")
            if line.startswith("data: "):
                data = line[6:]
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content", "")
                    if delta:
                        print(delta, end="", flush=True)
                        full += delta
                except json.JSONDecodeError:
                    pass
        print()
        return full
    except requests.exceptions.ConnectionError:
        cprint(C.RED, "\n❌ Cannot connect to llama.cpp server (port 8080).")
        binary = CONFIG["models"]["local_binary"]
        model  = CONFIG["models"]["local_model"]
        cprint(C.GRAY, f"   Start: {binary} -m {model} --port 8080 -ngl 0")
    except Exception as e:
        cprint(C.RED, f"\n❌ Local model error: {e}")
    return None

# ─────────────────────────────────────────────
# SLASH COMMANDS
# ─────────────────────────────────────────────

def handle_slash(cmd, conn, session_id, mode):
    """Returns (continue_loop, session_id)."""
    parts = cmd.strip().split(None, 1)
    base  = parts[0].lower()
    arg   = parts[1] if len(parts) > 1 else ""

    if base == "/help":
        cprint(C.CYAN, """
╔══════════════════════════════════════════╗
║           SanClaw Commands               ║
╠══════════════════════════════════════════╣
║ /help              This screen           ║
║ /sessions          List sessions         ║
║ /resume <id>       Resume session        ║
║ /new [name]        New session           ║
║ /delete <id>       Delete a session      ║
║ /deleteall         Delete ALL sessions   ║
║ /recall <query>    Search history        ║
║ /clear             Clear context         ║
║ /cd <path>         Change directory      ║
║ /pwd               Current directory     ║
║ /git-setup         Configure git auth    ║
║ /config            Show config path      ║
║ /exit /quit        Exit SanClaw          ║
╚══════════════════════════════════════════╝""")

    elif base == "/sessions":
        sessions = list_sessions(conn)
        if not sessions:
            cprint(C.YELLOW, "No sessions yet.")
        else:
            cprint(C.CYAN, "\n📚 Sessions:")
            for s in sessions:
                marker = " ◀" if s[0] == session_id else ""
                cprint(C.WHITE, f"  [{s[0]}] {s[1]} ({s[2]}) — {s[3][:16]}{marker}")

    elif base == "/resume":
        if not arg:
            cprint(C.YELLOW, "Usage: /resume <id>")
            return True, session_id
        try:
            sid = int(arg)
            s = get_session_by_id(conn, sid)
            if s:
                cprint(C.GREEN, f"✅ Resumed [{s[0]}] '{s[1]}'")
                return True, sid
            cprint(C.RED, f"❌ Session {sid} not found.")
        except ValueError:
            cprint(C.RED, "❌ Invalid ID.")

    elif base == "/new":
        name = arg or f"session_{datetime.datetime.now().strftime('%m%d_%H%M')}"
        sid = new_session(conn, name, mode)
        cprint(C.GREEN, f"✅ New session '{name}' (ID: {sid})")
        return True, sid

    elif base == "/delete":
        if not arg:
            cprint(C.YELLOW, "Usage: /delete <id>")
            return True, session_id
        try:
            sid = int(arg)
            s = get_session_by_id(conn, sid)
            if not s:
                cprint(C.RED, f"❌ Session {sid} not found.")
                return True, session_id
            cprint(C.YELLOW, f"Delete session [{sid}] '{s[1]}'? [y/N]: ", end="")
            if input().strip().lower() == "y":
                delete_session(conn, sid)
                cprint(C.GREEN, f"✅ Deleted session {sid}.")
                if sid == session_id:
                    new_sid = new_session(conn, f"session_{datetime.datetime.now().strftime('%m%d_%H%M')}", mode)
                    cprint(C.YELLOW, f"Started new session (ID: {new_sid})")
                    return True, new_sid
            else:
                cprint(C.GRAY, "Cancelled.")
        except ValueError:
            cprint(C.RED, "❌ Invalid ID.")

    elif base == "/deleteall":
        cprint(C.RED, "⚠️  Delete ALL sessions and history? [y/N]: ", end="")
        if input().strip().lower() == "y":
            delete_all_sessions(conn)
            sid = new_session(conn, f"session_{datetime.datetime.now().strftime('%m%d_%H%M')}", mode)
            cprint(C.GREEN, "✅ All sessions deleted. Fresh start.")
            return True, sid
        cprint(C.GRAY, "Cancelled.")

    elif base == "/recall":
        if not arg:
            cprint(C.YELLOW, "Usage: /recall <query>")
            return True, session_id
        results, method = search_messages(conn, arg)
        if not results:
            cprint(C.YELLOW, f"No results for: {arg}")
        else:
            cprint(C.CYAN, f"\n🔍 '{arg}' ({method}):")
            for r in results:
                cprint(C.GRAY, f"\n[{r[0]}] {r[3][:16]}")
                role_color = C.GREEN if r[1] == "user" else C.CYAN
                cprint(role_color, f"{r[1].upper()}: {r[2][:200]}")

    elif base == "/clear":
        sid = new_session(conn, f"fresh_{datetime.datetime.now().strftime('%m%d_%H%M')}", mode)
        cprint(C.YELLOW, "Context cleared (history kept).")
        return True, sid

    elif base == "/cd":
        path = os.path.expanduser(arg) if arg else os.path.expanduser("~")
        try:
            os.chdir(path)
            cprint(C.GREEN, f"📁 {os.getcwd()}")
        except Exception as e:
            cprint(C.RED, f"❌ {e}")

    elif base == "/pwd":
        cprint(C.WHITE, os.getcwd())

    elif base == "/git-setup":
        tool_git_setup()

    elif base == "/config":
        from config import CONFIG_PATH
        cprint(C.WHITE, f"Config:   {CONFIG_PATH}")
        cprint(C.WHITE, f"Database: {CONFIG['memory']['db_path']}")

    elif base in ("/exit", "/quit", "/q"):
        return False, session_id

    else:
        cprint(C.YELLOW, f"Unknown: {base} — type /help")

    return True, session_id

# ─────────────────────────────────────────────
# MAIN CHAT LOOP
# ─────────────────────────────────────────────

def chat_loop(mode):
    conn = init_db()

    stream_fn   = stream_groq if mode == "groq" else stream_local
    model_label = f"Groq/{CONFIG['models']['online']}" if mode == "groq" else f"Local/{os.path.basename(CONFIG['models']['local_model'])}"
    color       = C.CYAN if mode == "groq" else C.GREEN

    print()
    cprint(color, "╔══════════════════════════════════════╗")
    cprint(color, f"║  🐾 SanClaw  —  {mode.upper()}{' ' * (22 - len(mode))}║")
    cprint(color, f"║  {model_label[:36]:<36}║")
    cprint(color, "║  /help for commands                  ║")
    cprint(color, "╚══════════════════════════════════════╝")
    print()

    if mode == "local":
        cprint(C.YELLOW, "⚡ Ensure llama.cpp server is running on port 8080.")
        print()

    session_name = f"{'groq' if mode == 'groq' else 'local'}_{datetime.datetime.now().strftime('%m%d_%H%M')}"
    session_id   = new_session(conn, session_name, mode)
    cprint(C.GRAY, f"Session: {session_name} (ID: {session_id})")
    print()

    while True:
        cprint(C.GREEN, "You: ", end="")
        try:
            user_input = input().strip()
        except (KeyboardInterrupt, EOFError):
            print()
            cprint(C.YELLOW, "Bye! 👋")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            cont, session_id = handle_slash(user_input, conn, session_id, mode)
            if not cont:
                cprint(C.YELLOW, "Bye! 👋")
                break
            continue

        save_message(conn, session_id, "user", user_input)

        # Build context (with rolling summary if needed)
        context  = get_context_with_summary(conn, session_id)
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + context

        cprint(color, "\nSanClaw: ", end="")
        response_text = stream_fn(messages)

        if response_text is None:
            continue

        # Handle tool calls
        tool_calls = parse_tool_calls(response_text)
        if tool_calls:
            tool_results = []
            for tool_name, tool_args_str in tool_calls:
                try:
                    tool_args = json.loads(tool_args_str)
                except json.JSONDecodeError:
                    tool_args = {"cmd": tool_args_str}

                cprint(C.YELLOW, f"\n⚙️  {tool_name}")
                result = dispatch_tool(tool_name, tool_args)
                cprint(C.GRAY, "─" * 38)
                cprint(C.WHITE, result)
                cprint(C.GRAY, "─" * 38)
                tool_results.append(f"[{tool_name}]\n{result}")

            tool_summary  = "\n\n".join(tool_results)
            clean_response = strip_tool_calls(response_text)

            followup_messages = messages + [
                {"role": "assistant", "content": response_text},
                {"role": "user",      "content": f"Tool results:\n{tool_summary}"}
            ]
            cprint(color, "\nSanClaw: ", end="")
            followup = stream_fn(followup_messages)
            if followup:
                save_message(conn, session_id, "assistant", (clean_response + "\n\n" + followup).strip())
            else:
                save_message(conn, session_id, "assistant", response_text)
        else:
            save_message(conn, session_id, "assistant", response_text)

        print()

# ─────────────────────────────────────────────
# ENTRY POINTS
# ─────────────────────────────────────────────

def main_groq():
    chat_loop("groq")

def main_local():
    chat_loop("local")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "local":
        main_local()
    else:
        main_groq()
