#!/usr/bin/env bash
# The repo's checks. Exit 0 only when the branch is fit to review.
#
# The gate runs the main checkout's copy with the job's worktree as the working
# directory; CI runs it on every pull request. It detects the project in the
# working directory, so it works from the first scaffold PR of a new project and
# on an existing one. For a stack or layout it doesn't know, replace the
# detection below with your real commands.
#
# Keep it non-interactive, and never let it rewrite files (no --fix).
set -euo pipefail
export CI=1

# New work needs a test suite. Set to 0 to adopt the factory in a project that
# has none yet.
REQUIRE_TESTS=1

found=0
step() { echo; echo "==> $*"; "$@"; }
no_tests() {
  [ "$REQUIRE_TESTS" = 0 ] && { echo "warning: $1"; return 0; }
  echo "checks.sh: $1" >&2; exit 1
}

node_checks() {
  local pm lock
  if   [ -f pnpm-lock.yaml ]; then pm=pnpm; lock=pnpm-lock.yaml
  elif [ -f yarn.lock ]; then pm=yarn; lock=yarn.lock
  elif [ -f package-lock.json ]; then pm=npm; lock=package-lock.json
  else echo "checks.sh: package.json has no lockfile; commit one so installs are repeatable" >&2; exit 1
  fi
  # Reinstall only when the manifest or lockfile changed since the last install here.
  local want stamp=node_modules/.factory-install
  want="$(cat package.json "$lock" | git hash-object --stdin)"
  if [ "$(cat "$stamp" 2>/dev/null || true)" != "$want" ]; then
    case $pm in
      npm)  step npm ci --no-audit --no-fund ;;
      pnpm) step pnpm install --frozen-lockfile ;;
      yarn) step yarn install --frozen-lockfile ;;
    esac
    mkdir -p node_modules && echo "$want" > "$stamp"
  fi
  has() { node -e 'const s=JSON.parse(require("fs").readFileSync("package.json","utf8")).scripts||{};process.exit(s[process.argv[1]]?0:1)' "$1"; }
  has test || no_tests 'package.json has no "test" script'
  local s
  for s in lint typecheck test build; do
    if has "$s"; then step "$pm" run "$s"; fi
  done
}

python_checks() {
  local run=() py
  if [ -f uv.lock ]; then
    step uv sync --locked --all-extras --all-groups
    run=(uv run --locked)
  else
    if [ ! -d .venv ]; then
      for py in python3 python; do
        if "$py" -c 'import sys; sys.exit(sys.version_info[0] != 3)' >/dev/null 2>&1; then "$py" -m venv .venv; break; fi
      done
    fi
    # shellcheck disable=SC1091
    if [ -f .venv/Scripts/activate ]; then . .venv/Scripts/activate; else . .venv/bin/activate; fi
    local f
    for f in requirements.txt requirements-dev.txt; do
      if [ -f "$f" ]; then step python -m pip install -q --disable-pip-version-check -r "$f"; fi
    done
    if [ -f pyproject.toml ] && grep -q '^\[build-system\]' pyproject.toml; then
      step python -m pip install -q --disable-pip-version-check -e .
    fi
  fi
  if [ -f ruff.toml ] || grep -qs '^\[tool\.ruff' pyproject.toml; then step "${run[@]}" ruff check .; fi
  if [ -d tests ] || [ -d test ]; then step "${run[@]}" python -m pytest -q
  else no_tests "no tests/ folder"; fi
}

if [ -f package.json ]; then found=1; node_checks; fi
if [ -f pyproject.toml ] || [ -f requirements.txt ]; then found=1; python_checks; fi
if [ -f go.mod ]; then found=1; step go vet ./...; step go test ./...; step go build ./...; fi
if [ -f Cargo.toml ]; then found=1; step cargo clippy --locked --all-targets -- -D warnings; step cargo test --locked; fi

if [ "$found" = 0 ]; then
  branch="${GITHUB_HEAD_REF:-$(git branch --show-current)}"
  case "$branch" in
    factory/*)
      echo "checks.sh: no project detected (package.json, pyproject.toml, requirements.txt, go.mod or Cargo.toml)." >&2
      echo "A job must leave a project with runnable tests behind." >&2
      exit 1 ;;
    *) echo "No project here yet. The factory's first job creates it." ;;
  esac
fi
echo; echo "All checks passed."
