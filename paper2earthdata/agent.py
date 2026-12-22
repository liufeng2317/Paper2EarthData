"""Launch the coding agent of config.yaml in a working folder prepared with ``paper2earthdata init``.

The agent (``agent:`` in config.yaml, or ``review_agent:`` for the review of a generated evaluator: harness codex or
claude-code, model, reasoning effort, auth, sandbox) is run non-interactively with the task "Carry out AGENTS.md." and
works until it is done. It signs in one of two ways (``auth``):

- ``subscription``: the agent's own login, set up once with ``codex login`` or ``claude auth login`` (on a server
  without a browser, ``claude setup-token`` and its token in CLAUDE_CODE_OAUTH_TOKEN in .env); API keys in the
  environment are not passed on, so that the subscription is used;
- ``api``: the API key in the .env beside config.yaml, OPENAI_API_KEY for codex, ANTHROPIC_API_KEY for claude-code.

Without ``auth``, the API key is used where one is set, else the subscription.

With ``sandbox`` (the default), the agent runs confined by Landlock (``landlock.py``): it can write only its working
folder and its own folder beside it (``<dir>.agent/``: home, temporary files and its login folder, which holds only a
link to the login file), and read only these, the system, the Python environment, the paper2earthdata package, the
config.yaml and the targets of the inputs linked into the folder. The rest of the file system, among it the evaluator
and the reference data, the .env and the agent's other sessions, stays out of its reach. The network is not
restricted. PAPER2EARTHDATA_CODEX and PAPER2EARTHDATA_CLAUDE name the commands where they are not on PATH.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import config

TASK = "Carry out AGENTS.md."
HARNESSES = ("codex", "claude-code")
KEYS = {"codex": ("OPENAI_API_KEY", "CODEX_API_KEY"), "claude-code": ("ANTHROPIC_API_KEY",)}
LOGIN = {"codex": "codex login", "claude-code": "claude auth login"}
SYSTEM = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/proc", "/sys")   # read-only in the sandbox


def _binary(harness: str) -> str:
    name, var = ("codex", "PAPER2EARTHDATA_CODEX") if harness == "codex" else ("claude", "PAPER2EARTHDATA_CLAUDE")
    if os.environ.get(var):
        return os.environ[var]
    if shutil.which(name):
        return shutil.which(name)
    # the command installed with the editor extension (VS Code, Cursor)
    pattern = ("openai.chatgpt-*/bin/*/codex" if harness == "codex"
               else "anthropic.claude-code-*/resources/native-binary/claude")
    found = sorted(Path.home().glob(f".*/extensions/{pattern}"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise SystemExit(f"{name} not found: install it or set {var}")
    return str(found[-1])


def _auth(harness: str, mode: str | None, env: dict, section: str) -> str:
    """Set up ``env`` for the sign-in mode; the mode used."""
    keys = KEYS[harness]
    key = next((env[k] for k in keys if env.get(k)), None)
    mode = mode or ("api" if key else "subscription")
    if mode == "api":
        if not key:
            raise SystemExit(f"config.yaml: {section}.auth is api, but {keys[0]} is not set (in .env beside config.yaml)")
        if harness == "codex":          # codex exec reads CODEX_API_KEY
            env["CODEX_API_KEY"] = key
    elif mode == "subscription":
        for k in keys:
            env.pop(k, None)
    else:
        raise SystemExit(f"config.yaml: {section}.auth '{mode}' is not supported (api, subscription)")
    return mode


def _links(root: Path) -> list[str]:
    """The targets of the symbolic links in ``root`` (inputs linked with --link), through linked folders."""
    out = []
    for d, dirs, files in os.walk(root, followlinks=True):
        out += [str(Path(d, n).resolve()) for n in dirs + files if Path(d, n).is_symlink()]
    return out


def _login_link(link: Path, target: Path, missing: str) -> str:
    if not target.is_file():
        raise SystemExit(missing)
    if not link.is_symlink():
        link.symlink_to(target.resolve())
    return str(target.resolve())


def _sandbox(workdir: Path, harness: str, mode: str, binary: str, env: dict) -> list[str]:
    """The Landlock prefix of the agent's command; sets up ``env``: a private home, temporary folder and login
    folder in <workdir>.agent/, and a PATH of the Python environment and the agent's command."""
    from . import landlock
    if not landlock.available():
        raise SystemExit("the sandbox needs Landlock (Linux 5.13+): run without it with --no-sandbox "
                         "(or sandbox: false in config.yaml)")
    state = workdir.with_name(workdir.name + ".agent")
    bin_dir = str(Path(binary).resolve().parent)
    ro = [*SYSTEM, sys.prefix, sys.base_prefix, str(Path(__file__).resolve().parent), bin_dir, *_links(workdir)]
    if config.find(workdir):
        ro.append(str(config.find(workdir).resolve()))
    if harness == "codex":
        login = state / "codex"
        login.mkdir(parents=True, exist_ok=True)
        env["CODEX_HOME"] = str(login)
        # the account's managed policies, which codex fetches at start where its home has no copy of them
        policies = Path.home() / ".codex" / "cloud-config-bundle-cache.json"
        if policies.is_file() and not (login / policies.name).exists():
            shutil.copy2(policies, login / policies.name)
        if mode == "subscription":
            ro.append(_login_link(login / "auth.json", Path.home() / ".codex" / "auth.json",
                                  f"codex is not logged in: run `{LOGIN[harness]}`"))
    else:
        login = state / "claude"
        login.mkdir(parents=True, exist_ok=True)
        env["CLAUDE_CONFIG_DIR"] = str(login)
        if mode == "subscription" and not env.get("CLAUDE_CODE_OAUTH_TOKEN"):
            ro.append(_login_link(login / ".credentials.json", Path.home() / ".claude" / ".credentials.json",
                                  f"claude is not logged in: run `{LOGIN[harness]}` (or `claude setup-token`)"))
    for d in ("home", "tmp"):
        (state / d).mkdir(parents=True, exist_ok=True)
    env.update(HOME=str(state / "home"), TMPDIR=str(state / "tmp"),
               PATH=os.pathsep.join([str(Path(sys.executable).parent), bin_dir, "/usr/local/bin", "/usr/bin", "/bin"]))
    return [sys.executable, str(Path(landlock.__file__).resolve()), "--ro", *ro, "--rw", str(workdir), str(state), "/dev",
            "--"]


def command(workdir: Path, settings: dict, task: str = TASK, section: str = "agent",
            sandbox: bool = True) -> tuple[list[str], dict, str]:
    """The agent's command line, its environment and the sign-in mode."""
    harness, model, effort = settings.get("harness", "codex"), settings.get("model"), settings.get("reasoning_effort")
    if harness not in HARNESSES:
        raise SystemExit(f"config.yaml: {section}.harness '{harness}' is not supported ({', '.join(HARNESSES)})")
    env = dict(os.environ)
    mode = _auth(harness, settings.get("auth"), env, section)
    binary = _binary(harness)
    if harness == "codex":
        cmd = [binary, "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "-C", str(workdir)]
        cmd += [x for k, v in (("model", model), ("model_reasoning_effort", effort)) if v for x in ("-c", f'{k}="{v}"')]
    else:
        cmd = [binary, "-p", "--dangerously-skip-permissions"]
        cmd += [x for k, v in (("--model", model), ("--effort", effort)) if v for x in (k, str(v))]
    prefix = _sandbox(workdir, harness, mode, binary, env) if sandbox else []
    return prefix + cmd + [task], env, mode


def run(workdir: Path | str, task: str = TASK, section: str = "agent", sandbox: bool | None = None) -> int:
    """Run the agent of config.yaml (``section``: agent or review_agent) in ``workdir`` until it finishes; its exit
    code. ``sandbox``: None takes the setting of config.yaml (default: on)."""
    workdir = Path(workdir).resolve()
    if not (workdir / "AGENTS.md").is_file():
        raise SystemExit(f"{workdir} has no AGENTS.md: prepare it with paper2earthdata init (or evaluator init, review)")
    settings = config.load().get(section) or {}
    sandbox = settings.get("sandbox", True) if sandbox is None else sandbox
    cmd, env, mode = command(workdir, settings, task, section, sandbox)
    harness = settings.get("harness", "codex")
    print(f"{section}: {harness} {settings.get('model') or ''} ({mode}"
          + (f"; sign in once with `{LOGIN[harness]}`" if mode == "subscription" else "")
          + f"; {'sandboxed' if sandbox else 'no sandbox'}) in {workdir}", flush=True)
    return subprocess.call(cmd, cwd=workdir, env=env)
