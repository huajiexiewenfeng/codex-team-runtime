#!/bin/sh
set -eu
umask 077
resolve_tool() {
    tool=$(command -v "$1") || { printf 'Executable not found: %s\n' "$1" >&2; return 1; }
    case "$tool" in /*) ;; *) tool="$PWD/$tool";; esac
    [ -f "$tool" ] && [ -x "$tool" ] || { printf 'Not executable: %s\n' "$tool" >&2; return 1; }
    printf '%s\n' "$tool"
}
py=$(resolve_tool "${CODEX_TEAM_CONTEXT_PYTHON:-python3}")
node=$(resolve_tool "${NODE:-node}")
cd "$(dirname "$0")/.."
root=$(pwd -P)
: "${PROPOSAL_TMP:?set PROPOSAL_TMP to a private temporary parent directory}"
parent=$(cd "$PROPOSAL_TMP" && pwd -P)
box=$(mktemp -d "$parent/isolated.XXXXXXXX")
trap 'rm -rf "$box"' EXIT
isolated() { env -i PROPOSAL_ISOLATED=1 HOME="$box" TMPDIR="$box" PATH="$(dirname "$node"):/usr/bin:/bin" NODE="$node" "$@"; }
node=$(isolated "$py" -IB -c 'import os; print(os.path.realpath(os.environ["NODE"]))')
isolated "$py" -IB -m venv --copies --without-pip "$box/env"
python="$box/env/bin/python"
site=$(isolated "$python" -IB -c 'import sysconfig;print(sysconfig.get_path("purelib"))')
case "$site" in "$box"/*) ;; *) exit 3;; esac
printf 'import sys; sys.dont_write_bytecode=True\n%s\n' "$root/python/src" > "$site/project.pth"
isolated "$python" -IB python/tests/test_proposal_front.py -v "$@"
