# Software factory

Claude Code agents that turn GitHub issues into reviewed pull requests, for any project,
new or existing. `factory/README.md` explains how to use it and its settings.

## Install or update a project

The project needs to be a git repo on GitHub with no uncommitted changes. From this folder:

    git -C ../my-project switch -c update-software-factory
    ./install.sh ../my-project

It stages the files for you to review and commit. Running it again later updates the
project to this repo's current commit. It keeps the project's `config.json` settings,
its own `checks.sh`, and its `AGENTS.md`, and it stops if you have edited anything else.

After the first install:

1. Describe the project in its `AGENTS.md`.
2. Run `bash factory/checks.sh` there. It detects Node, Python, Go and Rust at the repo
   root; for anything else, put your commands in it. With no tests yet, set
   `REQUIRE_TESTS=0`.
3. Merge it to the project's main branch, then run `factory/bin/job labels` and
   `factory/bin/job doctor`.
4. In Claude Code: `/factory new <idea>`, then `/factory run`.

## Tests

    python -X utf8 -m unittest discover -s tests

GPLv3. Based on ZazenCodes' software-factory-claude-code-v2; see `factory/README.md`.
