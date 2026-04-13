import os
import re
import json
import subprocess
from config import CONFIG, C, cprint

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def _expand(path):
    """Expand ~ and env vars in any path."""
    if path:
        return os.path.expandvars(os.path.expanduser(path))
    return path

# ─────────────────────────────────────────────
# DESTRUCTIVE GUARD
# ─────────────────────────────────────────────

DESTRUCTIVE_PATTERNS = [
    r"\brm\b", r"\brmdir\b", r"\bdd\b", r">\s*/",
    r"\bformat\b", r"\bmkfs\b", r"\bchmod\s+777\b",
    r"\bgit\s+push\b", r"\bgit\s+reset\b", r"\bgit\s+force\b",
    r"--force", r"-f\b", r"\bgit\s+clean\b",
    r"\btruncate\b", r"\bshred\b"
]

def is_destructive(cmd):
    return any(re.search(p, cmd.lower()) for p in DESTRUCTIVE_PATTERNS)

def confirm_action(prompt):
    cprint(C.YELLOW, f"\n⚠️  Destructive: {prompt}")
    cprint(C.YELLOW, "   Confirm? [y/N]: ", end="")
    return input().strip().lower() == "y"

# ─────────────────────────────────────────────
# CORE TOOLS
# ─────────────────────────────────────────────

def tool_bash(cmd, cwd=None):
    if CONFIG["tools"]["confirm_destructive"] and is_destructive(cmd):
        if not confirm_action(cmd):
            return "❌ Cancelled."
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
            timeout=60, cwd=_expand(cwd) if cwd else None
        )
        out = result.stdout.strip()
        err = result.stderr.strip()
        if out and err:
            return f"STDOUT:\n{out}\n\nSTDERR:\n{err}"
        return out or err or "(no output)"
    except subprocess.TimeoutExpired:
        return "❌ Timed out after 60s."
    except Exception as e:
        return f"❌ {e}"

def tool_read_file(path):
    path = _expand(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        lines = content.split("\n")
        if len(lines) > 200:
            return f"[{len(lines)} lines — showing first 200]\n" + "\n".join(lines[:200])
        return content
    except FileNotFoundError:
        return f"❌ Not found: {path}"
    except Exception as e:
        return f"❌ {e}"

def tool_write_file(path, content):
    path = _expand(path)
    if CONFIG["tools"]["confirm_destructive"] and os.path.exists(path):
        if not confirm_action(f"overwrite {path}"):
            return "❌ Cancelled."
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"✅ Written: {path} ({len(content)} chars)"
    except Exception as e:
        return f"❌ {e}"

def tool_edit_file(path, old_text, new_text):
    path = _expand(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        if old_text not in content:
            return f"❌ Text not found in {path}"
        with open(path, "w", encoding="utf-8") as f:
            f.write(content.replace(old_text, new_text, 1))
        return f"✅ Edited: {path}"
    except FileNotFoundError:
        return f"❌ Not found: {path}"
    except Exception as e:
        return f"❌ {e}"

def tool_list_dir(path="."):
    path = _expand(path)
    try:
        items = sorted(os.listdir(path))
        result = []
        for item in items:
            full = os.path.join(path, item)
            if os.path.isdir(full):
                result.append(f"📁 {item}/")
            else:
                result.append(f"📄 {item} ({os.path.getsize(full)} bytes)")
        return "\n".join(result) if result else "(empty)"
    except Exception as e:
        return f"❌ {e}"

def tool_mkdir(path):
    """Create a directory (and parents) if it doesn't exist."""
    path = _expand(path)
    try:
        os.makedirs(path, exist_ok=True)
        return f"✅ Directory ready: {path}"
    except Exception as e:
        return f"❌ {e}"

def tool_delete_file(path):
    """Delete a file with destructive confirmation."""
    path = _expand(path)
    if CONFIG["tools"]["confirm_destructive"]:
        if not confirm_action(f"delete {path}"):
            return "❌ Cancelled."
    try:
        os.remove(path)
        return f"✅ Deleted: {path}"
    except FileNotFoundError:
        return f"❌ Not found: {path}"
    except Exception as e:
        return f"❌ {e}"

def tool_move_file(src, dst):
    """Move or rename a file/directory."""
    import shutil
    src, dst = _expand(src), _expand(dst)
    try:
        shutil.move(src, dst)
        return f"✅ Moved: {src} → {dst}"
    except Exception as e:
        return f"❌ {e}"

def tool_copy_file(src, dst):
    """Copy a file."""
    import shutil
    src, dst = _expand(src), _expand(dst)
    try:
        shutil.copy2(src, dst)
        return f"✅ Copied: {src} → {dst}"
    except Exception as e:
        return f"❌ {e}"

# ─────────────────────────────────────────────
# GIT TOOLS  (tilde-safe)
# ─────────────────────────────────────────────

def _git(args, cwd=None):
    """Run a git command in the given directory (tilde-expanded)."""
    resolved_cwd = _expand(cwd) if cwd else os.getcwd()
    cmd = f"git {args}"
    if CONFIG["tools"]["confirm_destructive"] and is_destructive(cmd):
        if not confirm_action(cmd):
            return "❌ Cancelled."
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
            timeout=60, cwd=resolved_cwd
        )
        out = result.stdout.strip()
        err = result.stderr.strip()
        if result.returncode != 0:
            return f"❌ {err or out}"
        return out or err or "✅ Done."
    except Exception as e:
        return f"❌ {e}"

def tool_git_init(cwd=None):
    """Initialize a new git repo in the given directory."""
    cwd = _expand(cwd) if cwd else os.getcwd()
    os.makedirs(cwd, exist_ok=True)
    return _git("init", cwd)

def tool_git_remote_add(url, remote="origin", cwd=None):
    """Add a remote. Removes existing remote with same name first to avoid conflicts."""
    # Remove if already exists (idempotent)
    _git(f"remote remove {remote}", cwd)
    return _git(f"remote add {remote} {url}", cwd)

def tool_git_remote_list(cwd=None):
    """List all remotes."""
    return _git("remote -v", cwd)

def tool_git_remote_set_url(url, remote="origin", cwd=None):
    """Change the URL of an existing remote."""
    return _git(f"remote set-url {remote} {url}", cwd)

def tool_git_status(cwd=None):
    return _git("status", cwd)

def tool_git_diff(cwd=None):
    return _git("diff", cwd)

def tool_git_log(n=10, cwd=None):
    return _git(f"log --oneline -n {n}", cwd)

def tool_git_add(files=".", cwd=None):
    return _git(f"add {files}", cwd)

def tool_git_branch(cwd=None):
    return _git("branch -a", cwd)

def tool_git_commit(message, cwd=None):
    return _git(f'commit -m "{message}"', cwd)

def tool_git_push(remote="origin", branch="", cwd=None):
    b = branch or _git("rev-parse --abbrev-ref HEAD", cwd).strip()
    return _git(f"push -u {remote} {b}", cwd)

def tool_git_pull(remote="origin", branch="", cwd=None):
    b = branch or _git("rev-parse --abbrev-ref HEAD", cwd).strip()
    return _git(f"pull {remote} {b}", cwd)

def tool_git_clone(url, dest="", cwd=None):
    return _git(f"clone {url} {dest}".strip(), cwd)

def tool_git_checkout(branch, create=False, cwd=None):
    flag = "-b" if create else ""
    return _git(f"checkout {flag} {branch}".strip(), cwd)

def tool_git_stash(action="push", message="", cwd=None):
    """Stash changes. action: push | pop | list | drop"""
    if action == "push":
        cmd = f'stash push -m "{message}"' if message else "stash"
    elif action == "pop":
        cmd = "stash pop"
    elif action == "list":
        cmd = "stash list"
    elif action == "drop":
        cmd = "stash drop"
    else:
        return f"❌ Unknown stash action: {action}"
    return _git(cmd, cwd)

def tool_git_merge(branch, cwd=None):
    return _git(f"merge {branch}", cwd)

def tool_git_tag(tag_name, message="", cwd=None):
    if message:
        return _git(f'tag -a {tag_name} -m "{message}"', cwd)
    return _git(f"tag {tag_name}", cwd)

def tool_git_config(key, value, global_scope=False, cwd=None):
    """Set a git config value (e.g. user.name, user.email)."""
    scope = "--global" if global_scope else "--local"
    return _git(f'config {scope} {key} "{value}"', cwd)

def tool_git_ignore(patterns, cwd=None):
    """Append patterns to .gitignore (creates it if missing)."""
    cwd = _expand(cwd) if cwd else os.getcwd()
    gitignore = os.path.join(cwd, ".gitignore")
    try:
        existing = ""
        if os.path.exists(gitignore):
            with open(gitignore, "r") as f:
                existing = f.read()
        lines = [p for p in patterns if p not in existing]
        if not lines:
            return "✅ All patterns already in .gitignore"
        with open(gitignore, "a") as f:
            f.write("\n" + "\n".join(lines) + "\n")
        return f"✅ Added to .gitignore: {', '.join(lines)}"
    except Exception as e:
        return f"❌ {e}"

def tool_git_full_push(repo_path, remote_url, commit_message="update", branch="main"):
    """
    One-shot: init → config gitignore → add remote → stage all → commit → push.
    Safe to run on an existing repo too.
    """
    path = _expand(repo_path)
    results = []

    # 1. Init if not already a repo
    if not os.path.exists(os.path.join(path, ".git")):
        results.append(("git_init", tool_git_init(path)))
    else:
        results.append(("git_init", "✅ Already a git repo."))

    # 2. Default gitignore for Python/Termux projects
    default_ignores = [
        "__pycache__/", "*.pyc", "*.pyo", "*.db", "*.db-journal",
        ".env", "*.log", "*.tmp", ".DS_Store", "history.db"
    ]
    results.append(("gitignore", tool_git_ignore(default_ignores, path)))

    # 3. Set remote
    results.append(("remote", tool_git_remote_add(remote_url, "origin", path)))

    # 4. Stage all
    results.append(("add", tool_git_add(".", path)))

    # 5. Commit
    results.append(("commit", tool_git_commit(commit_message, path)))

    # 6. Rename branch to main
    _git(f"branch -M {branch}", path)

    # 7. Push
    results.append(("push", tool_git_push("origin", branch, path)))

    # Format summary
    lines = [f"  {step}: {res}" for step, res in results]
    return "Git Full Push Summary:\n" + "\n".join(lines)

def tool_git_setup():
    """Interactive git auth setup guide."""
    cprint(C.CYAN, "\n🔧 Git Auth Setup")
    cprint(C.WHITE, "  1) SSH key (recommended for Termux)")
    cprint(C.WHITE, "  2) HTTPS Personal Access Token")
    cprint(C.YELLOW, "Choice [1/2]: ", end="")
    choice = input().strip()
    if choice == "1":
        cprint(C.CYAN, "\nSSH Setup Steps:")
        print("  ssh-keygen -t ed25519 -C 'termux'")
        print("  cat ~/.ssh/id_ed25519.pub")
        print("  → Add that key to GitHub: Settings → SSH Keys")
        print("  ssh -T git@github.com  (test connection)")
        print("\n  Then use: git remote add origin git@github.com:USER/REPO.git")
    elif choice == "2":
        cprint(C.CYAN, "\nHTTPS Token Setup Steps:")
        print("  GitHub → Settings → Developer Settings → Personal Access Tokens → Tokens (classic)")
        print("  Scopes needed: repo (full control)")
        print("\n  Option A - Store credentials permanently:")
        print("  git config --global credential.helper store")
        print("  (First push will ask username + token, then it's saved)")
        print("\n  Option B - Embed token in remote URL:")
        print("  git remote set-url origin https://TOKEN@github.com/USER/REPO.git")
    else:
        cprint(C.YELLOW, "Cancelled.")
        return
    auth = "ssh" if choice == "1" else "https"
    CONFIG["git"] = CONFIG.get("git", {})
    CONFIG["git"]["auth_method"] = auth
    from config import save_config
    save_config(CONFIG)
    cprint(C.GREEN, f"\n✅ Auth method '{auth}' saved to config.")

# ─────────────────────────────────────────────
# TOOL CALL PARSER / DISPATCHER
# ─────────────────────────────────────────────

_TOOL_PATTERN = re.compile(
    r"<tool>(.*?)</tool>\s*<args>(.*?)</args>", re.DOTALL
)

def parse_tool_calls(text):
    matches = _TOOL_PATTERN.findall(text)
    return [(m[0].strip(), m[1].strip()) for m in matches]

def strip_tool_calls(text):
    return _TOOL_PATTERN.sub("", text).strip()

def dispatch_tool(tool_name, tool_args):
    name = tool_name.strip().lower()
    a = tool_args

    dispatch = {
        # ── File & Shell ──
        "bash":             lambda: tool_bash(a.get("cmd", ""), a.get("cwd")),
        "read_file":        lambda: tool_read_file(a.get("path", "")),
        "write_file":       lambda: tool_write_file(a.get("path", ""), a.get("content", "")),
        "edit_file":        lambda: tool_edit_file(a.get("path", ""), a.get("old", ""), a.get("new", "")),
        "list_dir":         lambda: tool_list_dir(a.get("path", ".")),
        "mkdir":            lambda: tool_mkdir(a.get("path", "")),
        "delete_file":      lambda: tool_delete_file(a.get("path", "")),
        "move_file":        lambda: tool_move_file(a.get("src", ""), a.get("dst", "")),
        "copy_file":        lambda: tool_copy_file(a.get("src", ""), a.get("dst", "")),

        # ── Git ──
        "git_init":         lambda: tool_git_init(a.get("cwd")),
        "git_status":       lambda: tool_git_status(a.get("cwd")),
        "git_diff":         lambda: tool_git_diff(a.get("cwd")),
        "git_log":          lambda: tool_git_log(a.get("n", 10), a.get("cwd")),
        "git_add":          lambda: tool_git_add(a.get("files", "."), a.get("cwd")),
        "git_commit":       lambda: tool_git_commit(a.get("message", "update"), a.get("cwd")),
        "git_push":         lambda: tool_git_push(a.get("remote", "origin"), a.get("branch", ""), a.get("cwd")),
        "git_pull":         lambda: tool_git_pull(a.get("remote", "origin"), a.get("branch", ""), a.get("cwd")),
        "git_clone":        lambda: tool_git_clone(a.get("url", ""), a.get("dest", ""), a.get("cwd")),
        "git_branch":       lambda: tool_git_branch(a.get("cwd")),
        "git_checkout":     lambda: tool_git_checkout(a.get("branch", ""), a.get("create", False), a.get("cwd")),
        "git_remote_add":   lambda: tool_git_remote_add(a.get("url", ""), a.get("remote", "origin"), a.get("cwd")),
        "git_remote_list":  lambda: tool_git_remote_list(a.get("cwd")),
        "git_remote_set_url": lambda: tool_git_remote_set_url(a.get("url", ""), a.get("remote", "origin"), a.get("cwd")),
        "git_stash":        lambda: tool_git_stash(a.get("action", "push"), a.get("message", ""), a.get("cwd")),
        "git_merge":        lambda: tool_git_merge(a.get("branch", ""), a.get("cwd")),
        "git_tag":          lambda: tool_git_tag(a.get("tag", ""), a.get("message", ""), a.get("cwd")),
        "git_config":       lambda: tool_git_config(a.get("key", ""), a.get("value", ""), a.get("global", False), a.get("cwd")),
        "git_ignore":       lambda: tool_git_ignore(a.get("patterns", []), a.get("cwd")),
        "git_full_push":    lambda: tool_git_full_push(
                                a.get("path", "~/sanclaw"),
                                a.get("url", ""),
                                a.get("message", "update"),
                                a.get("branch", "main")
                            ),
        "git_setup":        lambda: tool_git_setup(),
    }

    fn = dispatch.get(name)
    if not fn:
        return f"❌ Unknown tool: {name}"

    try:
        return fn()
    except Exception as e:
        return f"❌ Tool error ({name}): {e}"
