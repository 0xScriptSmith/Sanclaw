import os
import json

CONFIG_PATH = os.path.expanduser("~/sanclaw/config.json")

DEFAULT_CONFIG = {
    "api_keys": {
        "groq": "gsk_Your_API_Key"
    },
    "models": {
        "online": "llama-3.3-70b-versatile",
        "local_server": "http://localhost:8080/v1/chat/completions",
        "local_binary": os.path.expanduser("~/llama.cpp/build/bin/llama-server"),
        "local_model":  "/sdcard/DCIM/ai-agent-sandbox/Agent/gemma-4-E2B-it-Q4_K_M.gguf"
    },
    "memory": {
        "max_context_messages": 40,
        "db_path": os.path.expanduser("~/sanclaw/history.db"),
        "summarize_after": 30,       # messages before rolling summary kicks in
        "summary_keep_recent": 10    # recent messages to keep verbatim after summary
    },
    "tools": {
        "confirm_destructive": True
    },
    "git": {
        "auth_method": "not_configured"
    }
}

def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f:
            return json.load(f)
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(DEFAULT_CONFIG, f, indent=2)
    print(f"[SanClaw] Config created at {CONFIG_PATH}")
    return DEFAULT_CONFIG

def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)

CONFIG = load_config()

# ── ANSI Colors (Termux-friendly) ──────────────

class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    CYAN   = "\033[96m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    RED    = "\033[91m"
    BLUE   = "\033[94m"
    GRAY   = "\033[90m"
    WHITE  = "\033[97m"

def cprint(color, text, end="\n"):
    print(f"{color}{text}{C.RESET}", end=end)
