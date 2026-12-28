# Software factory

This repo holds the factory itself, not an application. It gets installed into the
project it builds; `factory/README.md` has the steps. In that project, replace this
section with what the project is, its layout, how to set up a fresh checkout, how to
start the dev server on a given port, and the check commands.

## Checks

`bash factory/checks.sh` runs lint, typecheck, tests and build for whatever project it
finds. The factory's gate and CI both run it.

## Running it

`/factory new <idea>` plans issues. `/factory run` builds every open GitHub issue
labeled `factory` through intake → spec → build → gate → review → approve, one PR per
issue. State is in `factory/jobs/` (gitignored); `factory/bin/job` is its only writer.
Dashboard: `bash factory/bin/dashboard`, then open
http://localhost:8000/dashboard.html. See `factory/README.md`.

Each job works in its own git worktree, a full checkout of the repo at
`.worktrees/<job-id>` (gitignored). A tool run from the repo root that doesn't read
`.gitignore` sees those copies too; exclude `.worktrees/` in its config.
