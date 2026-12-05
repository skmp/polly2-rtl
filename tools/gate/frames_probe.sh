#!/bin/bash
# frames_probe.sh: the frame gate's mutant probe (tb/frames/mutants*.txt, make frames-mutants): make p2-offline-probe copies
# it beside p2-offline in the object folder (tools/gate/mutants.py runs a probe from there, in the repository's root):
#   <object folder>/frames_probe <capture folder> <config> [races]     tools/gate/frames_run.sh with that p2-offline
# With `races` (MT1) the case's VRAM-race renders are also checked against the pinned list tb/frames/races_expected.txt
# (tools/gate/races_expected.py, PLAN 5 D13): a render that leaves or enters the class, or whose count changes, fails the
# probe. MT1's timing made texctl_bank+0e4=900's race renders equal to refsw3 in every VRAM configuration, so the hazard
# detector switched off (hazard-off) shows only there: its race renders leave the list.
# A mutant that never ends a render (a region array read out of step) stops at FRAMES_PROBE_CLK_LIMIT clocks (50 M; the
# subset's longest render is 4.7 M at VR_LAT 8, 27 M under +vramvary) instead of p2-offline's 2e9.
d=$(cd "$(dirname "$0")" && pwd)
export P2_CLK_LIMIT=${P2_CLK_LIMIT:-${FRAMES_PROBE_CLK_LIMIT:-50000000}}
if [ "${3:-}" != races ]; then
  exec bash tools/gate/frames_run.sh "$1" "$2" "$d/run_$(basename "$1")_$2" "$d/p2-offline"
fi
log=$d/run_$(basename "$1")_$2.log
bash tools/gate/frames_run.sh "$1" "$2" "$d/run_$(basename "$1")_$2" "$d/p2-offline" > "$log" 2>&1
st=$?
cat "$log"
python3 tools/gate/races_expected.py --gate frames "$log" || st=1
exit $st
