#!/bin/bash
# timing_probe.sh: the timing harness's mutant probe (tb/timing/mutants.txt, make timing-harness-mutants): make
# p2-offline-tprobe copies it beside p2-offline in the object folder (tools/gate/mutants.py runs a probe from there, in the
# repository's root):
#   <object folder>/timing_probe <group>       the group's scenes (cut: the cut variant's cut / cutn; wout: the gate's
#                                              scenes of `all`; isp (MT1): the scenes the group's gated checks name)
#                                              through that p2-offline under tb/timing/k.txt's VRAM
#                                              configuration, then tools/timing/gate_timing.py --groups <group>
# The streams are build/timing/streams' (make timing-harness or timing-harness-mutants writes them first).
set -u
d=$(cd "$(dirname "$0")" && pwd)
g=$1
TM=tools/timing
SD=build/timing/streams
EMIT=build/timing/emit
VR_ROW=$(python3 -c "import sys; sys.path.insert(0, '$TM'); import tmlib; print(int(tmlib.read_cfg('VR_ROW')))")
case "$g" in
  cut)  v=cut; sel=$(python3 $TM/tm_items.py $SD/cut.txt --match '^cut' --split 1 | cut -f2) ;;
  wout) v=all; sel=$(python3 $TM/tm_items.py $SD/all.txt --match '^(bgonly 0 0 0 0|wout [0-6] [18] 0 0)$' --split 1 | cut -f2) ;;
  isp)  v=all; kf=$d/probe_isp_keys.txt
        python3 - > "$kf" <<'PYEOF'
import re
keys = []
for raw in open("tb/timing/gate.txt"):
    raw = raw.split("#")[0].strip()
    f = [x.strip() for x in raw.split("|")] if raw else []
    if len(f) < 4 or f[0] != "isp" or f[1].startswith("r") or f[1] == "fitdiff":
        continue
    for t in f[3:]:
        t = t.split("=", 1)[1] if re.match(r"^[0-9.]+ *=", t) else t
        for k in t.split(" - "):
            k = " ".join(k.split())
            if k and k not in keys:
                keys.append(k)
print("\n".join(keys))
PYEOF
        sel=$(python3 $TM/tm_items.py $SD/all.txt --keys "$kf" --split 1 | cut -f2) ;;
  *)    echo "timing_probe: no group $g"; exit 2 ;;
esac
log=$d/probe_$g.log
P2_VR_ROW=$VR_ROW bash $TM/tm_item.sh "$EMIT/tm-$v" "$SD/$v.txt" "$sel" "$log" "$d/p2-offline" || exit 1
python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$g" "$log"
