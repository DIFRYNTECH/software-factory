"""Install this factory into a project, or update a project that has it.

Usage: install.py <project folder>

Stages the result in the project and never commits. Stops without changing anything
when a file it would replace was written or edited in the project.
"""

import json
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
OWNED = ("factory/", ".claude/agents/", ".claude/skills/factory/")
# The project may change these; its version is then kept.
ADAPTABLE = {"factory/checks.sh", ".github/workflows/checks.yml"}
CONFIG, VERSION = "factory/config.json", "factory/VERSION"
SECTION = "## Software factory"


def git(repo, *args, check=True):
    res = subprocess.run(["git", *args], cwd=repo, capture_output=True)
    if check and res.returncode != 0:
        sys.exit(f"install: git {' '.join(args)}: {res.stderr.decode(errors='replace').strip()}")
    return res.stdout if res.returncode == 0 else None


def text(repo, *args):
    return git(repo, *args).decode().strip()


def files(commit):
    """{path: content} of every installable file at a commit of this repo."""
    names = text(SOURCE, "ls-tree", "-r", "--name-only", commit).splitlines()
    return {n: git(SOURCE, "show", f"{commit}:{n}") for n in names if n.startswith(OWNED) or n in ADAPTABLE}


def merged(default, own):
    """The project's settings, plus any setting that is new in the factory."""
    if isinstance(default, dict) and isinstance(own, dict):
        return {**{k: merged(v, own[k]) if k in own else v for k, v in default.items()},
                **{k: v for k, v in own.items() if k not in default}}
    return own


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__.strip())
    project = Path(argv[0]).resolve()
    if not project.is_dir() or Path(text(project, "rev-parse", "--show-toplevel")).resolve() != project:
        sys.exit(f"install: {project} isn't the root of a git repo")
    if project == SOURCE:
        sys.exit("install: that's the factory itself")
    for repo in (SOURCE, project):
        if text(repo, "status", "--porcelain"):
            sys.exit(f"install: {repo} has uncommitted changes; commit them first")

    current = lambda name: (project / name).read_bytes().replace(b"\r\n", b"\n") if (project / name).exists() else None
    commit = text(SOURCE, "rev-parse", "HEAD")
    new, old = files(commit), {}
    installed = current(VERSION)
    if installed:
        previous = installed.decode().strip()
        if git(SOURCE, "cat-file", "-e", f"{previous}^{{commit}}", check=False) is None:
            sys.exit(f"install: this copy of the factory doesn't have commit {previous}; run git pull")
        old = files(previous)

    changes, clashes, kept = {}, [], []
    for name in sorted(set(new) | set(old)):
        if name == CONFIG:
            continue
        mine = current(name)
        if mine == new.get(name):
            continue
        if mine is None or mine == old.get(name):
            changes[name] = new.get(name)
        elif name in ADAPTABLE and installed:
            kept.append(name)
        else:
            clashes.append(name)
    if clashes:
        sys.exit("install: nothing changed. These files were written or edited in the project:\n  "
                 + "\n  ".join(clashes) + "\nMove the edits to the factory repo or AGENTS.md, then try again.")

    default = json.loads(new[CONFIG])
    if current(CONFIG):
        config = merged(default, json.loads(current(CONFIG)))
    else:
        head = git(project, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
        config = {**default, "base_branch": head.decode().strip().removeprefix("origin/") if head else default["base_branch"]}
    changes[CONFIG] = (json.dumps(config, indent=2) + "\n").encode()
    changes[VERSION] = f"{commit}\n".encode()

    for name in (".gitignore", ".gitattributes"):
        have = (current(name) or b"").decode()
        lines = [l for l in git(SOURCE, "show", f"{commit}:{name}").decode().splitlines()
                 if l.strip() and not l.startswith("#") and l not in have.splitlines()]
        if lines:
            changes[name] = (have.rstrip("\n") + "\n\n" * bool(have) + "# Software factory\n" + "\n".join(lines) + "\n").encode()

    guide = (current("AGENTS.md") or b"").decode()
    if SECTION not in guide:
        template = git(SOURCE, "show", f"{commit}:templates/AGENTS.md").decode()
        if guide:
            template = template[template.index(SECTION):]
        changes["AGENTS.md"] = (guide.rstrip("\n") + "\n\n" * bool(guide)
                                + template.replace("{{project}}", project.name)).encode()
    if "@AGENTS.md" not in (current("CLAUDE.md") or b"").decode():
        mine = (current("CLAUDE.md") or b"").decode()
        changes["CLAUDE.md"] = ("@AGENTS.md\n" + ("\n" + mine if mine else "")).encode()

    changes = {n: c for n, c in changes.items() if c != current(n)}
    scripts = [n for n, c in changes.items() if c is not None and (n.startswith("factory/bin/") or n == "factory/checks.sh")]
    for name, content in changes.items():
        path = project / name
        if content is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            if name in scripts:
                path.chmod(0o755)
    if changes:
        git(project, "add", "-A", "--", *changes)
        if scripts:
            git(project, "add", "--chmod=+x", "--", *scripts)
    print(f"{'Updated' if installed else 'Installed'} to {commit[:7]}: {len(changes)} files staged in {project}, not committed.")
    for name in kept:
        print(f"Kept the project's own {name}.")
    if config["base_branch"] not in {"main", "master"}:
        print(f"Set the push branch in .github/workflows/checks.yml to {config['base_branch']}.")


main(sys.argv[1:])
