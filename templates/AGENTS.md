# {{project}}

What this project is and who uses it. Every factory agent reads this file, so put
anything specific to the project here, or point to a brief from here:

- what is in and out of scope, and rules that are easy to break;
- the layout, how to set up a fresh checkout, and how to start the dev server on a given
  port;
- users, design and brand;
- high-risk areas, and what a human must always see before it merges.

## Checks

`bash factory/checks.sh` runs lint, typecheck, tests and build for whatever project it
finds. The factory's gate and CI both run it.

## Software factory

`/factory new <idea>` plans issues. `/factory run` builds every open GitHub issue
labeled `factory` through intake → spec → build → gate → review → approve, one PR per
issue. State is in `factory/jobs/` (gitignored); `factory/bin/job` is its only writer.
Dashboard: `bash factory/bin/dashboard`, then open
http://localhost:8000/dashboard.html. See `factory/README.md`.

Each job works in its own git worktree, a full checkout of the repo at
`.worktrees/<job-id>` (gitignored). A tool run from the repo root that doesn't read
`.gitignore` sees those copies too; exclude `.worktrees/` in its config.
