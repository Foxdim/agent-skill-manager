"""Standalone Brain Army installer. Also runs from a pipe, before a checkout exists."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = "https://github.com/Foxdim/brain-army.git"
HOSTS = {
    "kilo": ("Kilo", ".agents"),
    "claude": ("Claude Code", ".claude"),
    "codex": ("Codex", ".codex"),
    "openclaw": ("OpenClaw", ".openclaw"),
    "hermes": ("Hermes", ".hermes"),
}


def destination(agent):
    return Path.home().resolve() / HOSTS[agent][1] / "skills" / "brain-army"


def detect():
    home = Path.home()
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    kilo = [config / "kilo", home / ".kilo", home / ".kilocode", destination("kilo")]
    for editor in (".vscode", ".vscode-server", ".cursor"):
        kilo.extend((home / editor / "extensions").glob("kilocode.kilo-code-*"))
    found = []
    for agent, (_, folder) in HOSTS.items():
        paths = kilo if agent == "kilo" else [home / folder]
        if any(p.is_dir() for p in paths) or shutil.which(agent):
            found.append(agent)
    return found


def read_key():
    if os.name == "nt":
        import msvcrt
        key = msvcrt.getwch()
        if key in ("\x00", "\xe0"):
            return {"H": "up", "P": "down"}.get(msvcrt.getwch())
        return key

    import select
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        key = os.read(fd, 1)
        if key == b"\x1b" and select.select([fd], [], [], 0.1)[0]:
            if os.read(fd, 1) in (b"[", b"O") and select.select([fd], [], [], 0.1)[0]:
                return {b"A": "up", b"B": "down"}.get(os.read(fd, 1))
        return key.decode("ascii", "ignore")
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, old)


def choose(found):
    options = found + [name for name in HOSTS if name not in found]
    selected = set(found)
    cursor = 0
    if found:
        print("Detected: " + ", ".join(HOSTS[name][0] for name in found))
    else:
        print("No agents detected. Choose where to install:")
    print("Up/Down: move   Space: toggle   Enter: confirm   Esc: cancel")
    while True:
        for index, name in enumerate(options):
            pointer = ">" if index == cursor else " "
            print(f"{pointer} [{'x' if name in selected else ' '}] {HOSTS[name][0]}", flush=True)
        key = read_key()
        if key in ("up", "k"):
            cursor = (cursor - 1) % len(options)
        elif key in ("down", "j"):
            cursor = (cursor + 1) % len(options)
        elif key == " ":
            selected.symmetric_difference_update([options[cursor]])
        elif key in ("\n", "\r"):
            return [name for name in options if name in selected]
        elif key in ("\x1b", "q", "\x03", "\x04", ""):
            return []
        print(f"\033[{len(options)}A", end="")


def git(*args, cwd=None):
    output = subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, encoding="utf-8", errors="replace", check=True)
    return output.stdout.strip()


def current(dest, repo):
    if dest.is_symlink() or dest.resolve() != dest:
        raise SystemExit(f"Refusing redirected installation: {dest}")
    if not dest.exists():
        return None
    if not (dest / ".git").is_dir() or (dest / ".git").is_symlink():
        raise SystemExit(f"Not a Brain Army checkout: {dest}")
    if git("config", "--get", "remote.origin.url", cwd=dest) != repo:
        raise SystemExit(f"Unexpected origin in {dest}")
    if git("--no-optional-locks", "status", "--porcelain", cwd=dest):
        raise SystemExit(f"Preserve local changes in {dest} before updating.")
    return git("rev-parse", "HEAD", cwd=dest)


def install(args, targets):
    ref = args.tag or args.branch
    before = {dest: current(dest, args.repo) for dest in targets.values()}
    print("Checking Brain Army...", flush=True)
    # Review one snapshot for every selected host, then fetch that exact revision.
    with tempfile.TemporaryDirectory(prefix="brain-army-") as tmp:
        git("clone", "--quiet", "--no-local", "--single-branch", "--branch", ref, "--", args.repo, tmp)
        sha = git("rev-parse", "HEAD", cwd=tmp)
        for file in ("SKILL.md", "scripts/brain_army.py"):
            if not (Path(tmp) / file).is_file():
                raise SystemExit(f"Not a Brain Army revision: missing {file}")
        updates = set(before.values()) - {None, sha}
        for old in sorted(updates):
            git("merge-base", "--is-ancestor", old, sha, cwd=tmp)
            print(f"Update {old[:10]} -> {sha} ({ref})")
            print(git("diff", "--no-ext-diff", "--no-textconv", "--stat", old, sha, cwd=tmp))
        if updates and not args.yes:
            if not sys.stdin.isatty():
                raise SystemExit("Update pending. Run in a terminal to review and approve it.")
            answer = input("Apply these updates? [y/N/diff] ").strip().lower()
            if answer in ("d", "diff"):
                for old in sorted(updates):
                    print(git("diff", "--no-ext-diff", "--no-textconv", old, sha, cwd=tmp))
                answer = input("Apply these updates? [y/N] ").strip().lower()
            if answer not in ("y", "yes"):
                print("Cancelled. No changes made.")
                return False

        subprocess.run([sys.executable, str(Path(tmp) / "scripts/brain_army.py"), "check", "--strict"],
                       check=True, stdout=subprocess.DEVNULL)
        for agent, dest in targets.items():
            if current(dest, args.repo) != before[dest]:
                raise SystemExit(f"Installation changed during setup: {dest}")
            if not before[dest]:
                dest.parent.mkdir(parents=True, exist_ok=True)
                git("clone", "--quiet", "--no-local", "--", tmp, str(dest))
                git("remote", "set-url", "origin", args.repo, cwd=dest)
                action = "Installed"
            elif before[dest] != sha:
                git("fetch", "--quiet", "--no-tags", "--", tmp, "HEAD", cwd=dest)
                git("merge", "--ff-only", sha, cwd=dest)
                action = "Updated"
            else:
                action = "Up to date"
            cli = [sys.executable, str(dest / "scripts/brain_army.py")]
            if agent in ("kilo", "claude"):
                subprocess.run([*cli, "commands", "--agent", agent, "--scope", "global"], check=True,
                               stdout=subprocess.DEVNULL)
            print(f"{action}: {HOSTS[agent][0]} ({sha[:10]})")
    return True


def main():
    parser = argparse.ArgumentParser(description="Install or update Brain Army for detected agents.")
    parser.add_argument("--agent", choices=HOSTS, action="append", help="select a host (repeatable)")
    parser.add_argument("--repo", default=os.getenv("BRAIN_ARMY_REPO") or os.getenv("AGENT_SKILL_MANAGER_REPO") or REPO)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--tag")
    parser.add_argument("--dest", type=Path)
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--skill", action="append", default=[])
    parser.add_argument("--yes", action="store_true", help="accept detected agents and approve updates")
    args = parser.parse_args()
    if sys.version_info < (3, 10) or not shutil.which("git"):
        parser.error("Git and Python 3.10+ are required.")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR"):
        os.environ.pop(name, None)
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    if not args.repo.startswith("https://"):
        args.repo = Path(args.repo).expanduser().resolve(strict=True).as_posix()
    # curl | bash and irm | iex use stdin for the script, not key presses.
    if sys.argv[0] == "-" and sys.stdout.isatty() and not sys.stdin.isatty():
        try:
            sys.stdin = open("CONIN$" if os.name == "nt" else "/dev/tty", "r")
        except OSError:
            pass
    print("Brain Army | Install or update", flush=True)
    agents = args.agent or (["kilo"] if args.dest else detect())
    if not (args.agent or args.dest or args.yes) and sys.stdin.isatty() and sys.stdout.isatty():
        agents = choose(agents)
        if not agents:
            print("Cancelled. No changes made.")
            return
    if not agents:
        parser.error("No supported agents detected. Run in a terminal to choose an agent.")
    if len(agents) > 1 and (args.dest or args.init):
        parser.error("--dest and --init need a single selected agent.")
    targets = {a: args.dest.expanduser().absolute() if args.dest else destination(a) for a in agents}
    if not install(args, targets):
        return
    if args.init:
        agent = agents[0]
        cli = [sys.executable, str(targets[agent] / "scripts/brain_army.py")]
        yes = ["--yes"] if args.yes else []
        skills = [part for skill in args.skill for part in ("--skill", skill)]
        subprocess.run([*cli, "init", "--agent", agent, *yes, *skills], check=True)
        if skills:
            subprocess.run([*cli, "sync", "--no-deps", *yes], check=True)
    else:
        print("Reload your agent to pick up changes.")
        if set(agents) & {"kilo", "claude"}:
            print("Kilo / Claude Code: /brain-army init")
        if set(agents) - {"kilo", "claude"}:
            print('Other agents: ask "Initialize Brain Army in this project".')


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("Cancelled.")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Setup stopped: {Path(exc.cmd[0]).name} exited with status {exc.returncode}.")
    except OSError as exc:
        sys.exit(f"Setup stopped: {exc}")
