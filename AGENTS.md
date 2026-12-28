# software-factory

The factory itself. Projects get it with `install.sh`; it must work for any of them.

- `factory/`, `.claude/` and `.github/workflows/checks.yml` are installed into projects.
  Never put anything about one project in them: that belongs in the project's `AGENTS.md`.
- `templates/AGENTS.md` starts a project's `AGENTS.md`.
- `install.py` and `tests/` stay here.
- Everything must run on Windows (Git Bash), macOS and Linux.

Tests: `python -X utf8 -m unittest discover -s tests`
