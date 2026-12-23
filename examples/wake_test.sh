#!/bin/sh
set -eu
umask 077
py=$(command -v "${CODEX_TEAM_CONTEXT_PYTHON:-python3}")
node=$(command -v "${NODE:-node}")
cd "$(dirname "$0")/.."
home=$(mktemp -d "${TMPDIR:-/tmp}/wake.XXXXXXXX")
trap 'rmdir "$home"' EXIT
env -i HOME="$home" TMPDIR="$home" PATH="$(dirname "$node"):/usr/bin:/bin" PYTHONPATH="$PWD/python/src" "$py" -B -m unittest discover -s python/tests -p test_wake.py -v
