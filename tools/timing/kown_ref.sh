#!/bin/bash
# kown_ref.sh: refsw3-offline (the pinned refcore) on one timemeas emission, as the console's log, for
# tools/timing/gate_kown.py (which pixels refsw3 has as the console has them; PLAN D20, docs/timing.md 21).
#
#   tools/timing/kown_ref.sh <emission program> <readback folder> <refsw3-offline> <log>
set -eu -o pipefail
prog=$1 rb=$2 ref=$3 log=$4
rm -rf "$rb" && mkdir -p "$rb"
"$prog" "$rb" | "$ref" - > "$log"
n=$(grep -c '^D ' "$log" || true)
[ "$n" -gt 0 ] || { echo "kown_ref: no scene in $log: FAIL"; exit 1; }
echo "kown_ref: $(basename "$prog"): $n scenes: PASS"
