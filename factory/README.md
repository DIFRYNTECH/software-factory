# Software factory

Turns GitHub issues into reviewed pull requests. Works on Windows (Git Bash), macOS
and Linux, in an empty repo or an existing one.

    /factory new <idea>    plan a project or large feature as issues, for your approval
    /factory run           build every open issue labeled `factory`
    /factory run <n>       build one issue
    /factory <anything>    ask about jobs, give feedback, file a feature

Needs Git, Python 3.10+, Claude Code 2.1.257+ and a signed-in `gh`. UI jobs also need
`agent-browser`. `factory/bin/job doctor` reports what is missing.

## One factory, any project

The agents, skill and scripts are the same in every project. Never write project details
into them. What differs lives in:

- `AGENTS.md`: what the project is, its brief, scope, rules, users, design, high-risk
  areas, and what a human must always see. Every agent reads it.
- `factory/config.json` and `factory/checks.sh`: branch, limits and check commands.

## Defaults worth knowing (`config.json`)

- `auto_merge: false`: the factory never merges; you merge each PR.
- `concurrency: 1`: one job at a time. Raise it once you trust the results.
- `ci_checks`: GitHub checks that must pass on the pushed commit before a PR is
  approved. `[]` turns this off.
- `protected_paths`: jobs can't edit the factory, its checks or its CI.

## Add it to an existing project

1. Copy `factory/` (without `jobs/`), `.claude/agents/`, `.claude/skills/factory/` and
   `.github/workflows/{checks,factory-tests}.yml`. Check for name clashes first.
2. Append this repo's `.gitattributes` lines, and `/factory/jobs/` and `/.worktrees/` to
   `.gitignore`.
3. Set `base_branch` and `merge_method` in `config.json`, and the branch in the workflows.
4. Run `bash factory/checks.sh`. It detects Node, Python, Go and Rust projects at the
   repo root. For anything else, put your commands in it. With no test suite yet, set
   `REQUIRE_TESTS=0`.
5. Add the "Running it" section of `AGENTS.md` to that project's, along with how to
   set up a checkout and start its dev server on a given port.
6. Commit, push, then run `factory/bin/job labels` and `factory/bin/job doctor`.

## Tests

    python -X utf8 -m unittest discover -s factory/tests

## Origin and license

Based on [software-factory-claude-code-v2](https://github.com/zazencodes/zazencodes-season-3/tree/main/src/software-factory-claude-code-v2)
by ZazenCodes, GPLv3 (see `LICENSE`). Modified December 2026: Windows support, new-project
planning, dependency-ordered issues, a CI requirement, a gate time limit, merging off by
default, setup checks and tests. This license covers the factory files here and in
`.claude/`.
