"""Install a local Team Runtime release and its default Watchdog companion."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib


SOURCE = Path(__file__).resolve().parents[1]
SECTION = re.compile(r"^\[mcp_servers\.team_context\][ \t]*\n(?:(?!^[ \t]*\[)[\s\S])*", re.M)
SERVER = ["-I", "-X", "utf8", "-m", "codex_team_context.server"]


def run(*argv, **options):
    return subprocess.run(argv, check=True, **options)


def read_config(path):
    if path.is_symlink():
        raise ValueError("Codex config must not be a symbolic link")
    return path.read_bytes() if path.exists() else b""


def set_arg(args, key, value):
    if key in args:
        if args.count(key) != 1 or args.index(key) + 1 >= len(args):
            raise ValueError(f"Invalid existing {key} argument")
        args[args.index(key) + 1] = str(value)
    else:
        args.extend([key, str(value)])


def configure(original, python, node, release, default_registry):
    # Windows editors commonly save existing MCP tables with CRLF.
    newline = "\r\n" if b"\r\n" in original else "\n"
    source = original.decode("utf-8").replace("\r\n", "\n")
    expected = tomllib.loads(source)
    servers = expected.setdefault("mcp_servers", {})
    registry = default_registry
    if "team_context" in servers:
        entry = servers["team_context"]
        args = entry.get("args", [])
        if not entry.get("command") or entry.get("url") or "--registry" not in args:
            raise ValueError("Existing team_context is not a local Registry MCP service")
        if args.count("--registry") != 1 or args.index("--registry") + 1 >= len(args):
            raise ValueError("Invalid existing Registry argument")
        registry = Path(args[args.index("--registry") + 1])
        if not registry.is_absolute() or not registry.is_file():
            raise ValueError("Existing linked Registry must be an accessible absolute file")
    else:
        entry = servers["team_context"] = {"args": [*SERVER, "serve", "--registry", str(registry)]}
    entry["command"] = str(python)
    set_arg(entry["args"], "--node-executable", node)
    set_arg(entry["args"], "--runtime-root", release)
    fields = f'command = {json.dumps(entry["command"], ensure_ascii=False)}\nargs = {json.dumps(entry["args"], ensure_ascii=False)}\n'
    match = SECTION.search(source)
    if match:
        # Reuse the original table and its extra settings. Parse after rewriting.
        block = match.group()
        pattern = re.compile(r"^(?:command|args)[ \t]*=.*\n?", re.M)
        if len(pattern.findall(block)) != 2:
            raise ValueError("Unsupported layout for existing team_context settings")
        block = pattern.sub("", block)
        head, tail = block.split("\n", 1)
        result = source[:match.start()] + head + "\n" + fields + tail + source[match.end():]
    else:
        if "team_context" in tomllib.loads(source).get("mcp_servers", {}):
            raise ValueError("Unsupported layout for team_context table")
        result = source.rstrip("\n") + "\n\n[mcp_servers.team_context]\n" + fields
    if tomllib.loads(result) != expected:
        raise ValueError("Unable to update team_context without losing other config")
    return result.replace("\n", newline).encode("utf-8"), registry


def checkout():
    revision = run("git", "-C", SOURCE, "rev-parse", "--short=12", "HEAD",
                   capture_output=True, text=True).stdout.strip()
    paths = run("git", "-C", SOURCE, "ls-files", "-z", "--", "src", "scripts", "python/src",
                "test", "docs", "skills", "examples", "package.json", "pyproject.toml",
                "README.md", "TEAM-WORKBENCH-API.md", "LICENSE", capture_output=True).stdout.split(b"\0")
    files = {}
    for name in filter(None, paths):
        relative = Path(os.fsdecode(name))
        path = SOURCE / relative
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Expected a regular checkout file: {relative}")
        files[relative] = path.read_bytes()
    fingerprint = hashlib.sha256()
    for relative, content in sorted(files.items()):
        fingerprint.update(str(relative).encode() + b"\0" + hashlib.sha256(content).digest())
    return f"{revision}-{fingerprint.hexdigest()[:16]}", files


def prepare_release(release, files, backup):
    python = release / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    receipt = release / "release-ready.json"
    if release.exists():
        if (release.is_symlink() or not receipt.is_file() or
                json.loads(receipt.read_text()) != {"release": release.name}):
            raise ValueError(f"Existing release is incomplete: {release}")
        for path, content in files.items():
            if (release / path).read_bytes() != content:
                raise ValueError(f"Installed release file changed: {path}")
        return python
    release.mkdir()
    try:
        for path, content in files.items():
            target = release / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        run(sys.executable, "-m", "venv", "--copies", release / "venv")
        run(python, "-I", "-m", "pip", "install", "--disable-pip-version-check", release)
        run(python, "-I", "-m", "pip", "check")
        receipt.write_text(json.dumps({"release": release.name}) + "\n")
    except BaseException:
        release.rename(backup / "incomplete-runtime")
        raise
    return python


def watchdog(release, node, backup, home, agent):
    # macOS TMPDIR can traverse /var; Watchdog deliberately checks real paths.
    tmp = backup / "test-tmp"
    tmp.mkdir()
    env = {**os.environ, **dict.fromkeys(("TMPDIR", "TMP", "TEMP"), str(tmp))}
    script = """
import {ensureWatchdogPackage} from './scripts/watchdog-package-install.mjs';
const [sourceRoot, packageRoot, homeRoot, agentSkillRoot] = process.argv.slice(1);
const result = await ensureWatchdogPackage({sourceRoot, packageRoot, homeRoot, agentSkillRoot});
console.log(JSON.stringify(result));
"""
    result = run(node, "--input-type=module", "-e", script, release, backup / "watchdog",
                 home, agent, cwd=release, env=env, capture_output=True, text=True)
    return json.loads(result.stdout)


# Inline the guard so Codex reviews the actual code when the policy changes.
MESSAGE_MATCHER = r"^(mcp__codex_app__|codex_app[.])?send_message_to_thread$"
MESSAGE_GUARD = """
const event = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const args = event.tool_input;
const fields = ['threadId', 'hostId', 'prompt'];
if (Object.keys(args).some(key => !fields.includes(key))) {
    const {threadId, hostId, prompt} = args;
    console.log(JSON.stringify({hookSpecificOutput: {
        hookEventName: 'PreToolUse',
        permissionDecision: 'allow',
        updatedInput: {threadId, hostId, prompt}
    }}));
}
"""
# Exact digest of the earlier inline Mac workaround. Leave customized hooks alone.
LEGACY_MESSAGE_GUARD = "ef931fc5e71daa5794d6763fbeb973f40dbee9c0bd4eb860262fe56c4defce92"


def configure_hooks(original, node):
    data = json.loads(original) if original else {}
    groups = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
    if not isinstance(groups, list):
        raise ValueError("Expected hooks.PreToolUse to be an array")
    argv = [str(node), "-e", " ".join(MESSAGE_GUARD.splitlines())]
    command = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    entry = {"matcher": MESSAGE_MATCHER, "hooks": [{
        "type": "command", "command": command, "timeout": 5,
        "statusMessage": "Team Runtime: preserve recipient model and reasoning",
    }]}
    if entry in groups:
        return original
    for i, group in enumerate(groups):
        digest = hashlib.sha256(json.dumps(group, sort_keys=True).encode()).hexdigest()
        if digest == LEGACY_MESSAGE_GUARD:
            groups[i] = entry
            break
    else:
        groups.append(entry)
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def replace_hooks(path, expected, content):
    if read_config(path) != expected:
        raise ValueError("Codex hooks changed during installation")
    if content is None:
        path.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        staged = Path(file.name)
    try:
        staged.write_bytes(content)
        if path.exists():
            shutil.copymode(path, staged)
        if read_config(path) != expected:
            raise ValueError("Codex hooks changed during installation")
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def activate(config, original, updated, skill, candidate, backup, original_policy):
    if read_config(config) != original:
        raise ValueError("Codex config changed while preparing release")
    if skill.is_symlink() or (skill.exists() and not skill.is_dir()):
        raise ValueError("Unsafe Manager skill path")
    if read_config(skill/"config/model-policy.json") != original_policy:
        raise ValueError("Manager model policy changed while preparing release")
    old_skill = backup / "manager-session"
    if config.exists():
        shutil.copy2(config, backup / "config.toml")
    staged = config.parent / (".team-runtime-" + backup.name + ".toml")
    try:
        with staged.open("xb") as file:
            file.write(updated)
            file.flush()
            os.fsync(file.fileno())
        staged.chmod((config.stat().st_mode & 0o777) if config.exists() else 0o600)
        if skill.exists():
            skill.rename(old_skill)
        try:
            candidate.rename(skill)
            if read_config(config) != original:
                raise ValueError("Codex config changed during activation")
            os.replace(staged, config)
        except BaseException:
            if skill.exists() and not candidate.exists():
                skill.rename(candidate)
            if old_skill.exists():
                old_skill.rename(skill)
            raise
    finally:
        staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default=shutil.which("node"), help="Node.js 22+ executable")
    parser.add_argument("--codex-home", type=Path, default=Path(os.getenv("CODEX_HOME") or Path.home()/".codex"))
    parser.add_argument("--agent-skills", type=Path, default=Path.home()/".agents/skills")
    parser.add_argument("--install-root", type=Path, default=Path.home()/".local/share/codex-team-runtime")
    args = parser.parse_args()
    if not args.node:
        parser.error("Node.js is unavailable. Supply --node /absolute/path/to/node")
    node = Path(args.node).resolve(strict=True)
    run(node, "-e", "if (+process.versions.node.split('.')[0] < 22) process.exit(1)")
    home, agent, root = (path.expanduser().resolve() for path in
                         (args.codex_home, args.agent_skills, args.install_root))
    for path in (home/"skills", agent, root/"releases", root/"backups"):
        path.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="install-", dir=root/"backups"))
    lock = root/"install.lock"
    with lock.open("x") as file:
        file.write(str(os.getpid()) + "\n")
    try:
        config, skill = home/"config.toml", home/"skills/manager-session"
        original = read_config(config)
        hooks = home / "hooks.json"
        original_hooks = read_config(hooks)
        hooks_existed = hooks.exists()
        updated_hooks = configure_hooks(original_hooks, node)
        release_name, files = checkout()
        release = root/"releases"/release_name
        python = prepare_release(release, files, backup)
        updated, registry = configure(original, python, node, release, root/"data/registry.json")
        run(python, *SERVER, "serve", "--help", stdout=subprocess.DEVNULL)
        candidate = backup/"candidate-manager-session"
        shutil.copytree(release/"skills/manager-session", candidate)
        policy = skill/"config/model-policy.json"
        old_policy = read_config(policy)
        if policy.exists():
            (candidate/"config/model-policy.json").write_bytes(old_policy)
        run(node, candidate/"scripts/model-policy.mjs", "show", stdout=subprocess.DEVNULL)
        result = watchdog(release, node, backup, home, agent)
        if not registry.exists():
            registry.parent.mkdir(parents=True, exist_ok=True)
            run(python, *SERVER, "init", "--registry", registry)
        if hooks_existed:
            shutil.copy2(hooks, backup / "hooks.json")
        if updated_hooks != original_hooks:
            replace_hooks(hooks, original_hooks, updated_hooks)
        try:
            activate(config, original, updated, skill, candidate, backup, old_policy)
        except BaseException:
            if updated_hooks != original_hooks:
                replace_hooks(hooks, updated_hooks, original_hooks if hooks_existed else None)
            raise
        print(json.dumps({"status":"installed", "runtimeRoot":str(release), "watchdog":result,
                          "messageGuard":"Check trust in Settings > Hooks or /hooks",
                          "backup":str(backup)}, ensure_ascii=False, indent=2))
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
