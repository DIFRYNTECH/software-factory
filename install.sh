#!/usr/bin/env bash
# Install the factory into a project, or update it there. Usage: ./install.sh <project folder>
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for py in python3 python py; do
  if "$py" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1 </dev/null; then
    exec "$py" -X utf8 "$here/install.py" "$@"
  fi
done
echo "install: Python 3.10 or later not found on PATH" >&2
exit 1
