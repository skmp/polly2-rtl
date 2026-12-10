#!/bin/bash
# timing_probe.sh: the timing harness's mutant probe (tb/timing/mutants.txt, make timing-harness-mutants): make
# p2-offline-tprobe copies it beside p2-offline in the object folder (tools/gate/mutants.py runs a probe from there, in the
# repository's root):
#   <object folder>/timing_probe <group>       the group's scenes (cut: the cut variant's cut / cutn; wout: the gate's
#                                              scenes of `all`; any other group (isp MT1, ispq MT2): the scenes the
#                                              group's gated checks name, from the all stream or else the cut one)
#                                              through that p2-offline under tb/timing/k.txt's VRAM
#                                              configuration, then tools/timing/gate_timing.py --groups <group>
#   <object folder>/timing_probe order        MT3: the order variant (live, the palette clock) through that p2-offline,
#                                              then tools/timing/gate_order.py's gated lines of tb/timing/order.txt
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
  order) # MT3: the order variant live with the palette writes, gate_order.py's gated lines (tb/timing/order.txt)
        python3 $TM/tm_order_writes.py > "$d/probe_order_pal.txt" 2>/dev/null || exit 1
        P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_order_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-order" - 'match:^order ' \
          "$d/probe_order_run.log" "$d/p2-offline" || exit 1
        python3 $TM/tm_log.py "$d/probe_order_run.log" > "$d/probe_order.log" || exit 1
        exec python3 $TM/gate_order.py --spec tb/timing/order.txt --only gate order="$d/probe_order.log" ;;
  *)    # isp (MT1), ispq (MT2), any later stage: the scenes the group's gated checks name (not r<kind>, not fit / fitdiff / fitruns), each
        # from the stream that has it (all, else cut: MT2's cut scenes)
        kf=$d/probe_${g}_keys
        python3 - "$g" "$SD" "$kf" <<'PYEOF' || exit 1
import os, re, sys
sys.path.insert(0, "tools/timing")
import tmlib
g, sd, kf = sys.argv[1:4]
keys = []
for raw in open("tb/timing/gate.txt"):
    raw = raw.split("#")[0].strip()
    f = [x.strip() for x in raw.split("|")] if raw else []
    # (a fit's points, fit / fitdiff / fitruns, are never gated: PLAN 0 rule 6; rfitruns is reported)
    if len(f) < 4 or f[0] != g or f[1] in ("rabs", "rdiff", "rslope", "rmdiff", "rruns", "rhidden", "rfitruns", "fit", "fitdiff", "fitruns"):
        continue
    ts = f[4:] if f[1] == "runs" else f[3:]
    for t in ts:
        t = t.split("=", 1)[1] if re.match(r"^[0-9.]+ *=", t) else t
        for k in t.split(" - "):
            k = " ".join(k.split())
            if k and k not in keys:
                keys.append(k)
if not keys:
    sys.exit(f"timing_probe: no gated check of group {g}")
have = {v: {s["key"] for s in tmlib.index_stream(os.path.join(sd, v + ".txt")) if s["n"]} for v in ("all", "cut")}
for v in ("all", "cut"):
    open(f"{kf}_{v}.txt", "w").write("".join(k + "\n" for k in keys if k in have[v] and (v == "all" or k not in have["all"])))
miss = [k for k in keys if k not in have["all"] and k not in have["cut"]]
if miss:
    sys.exit(f"timing_probe: not in a stream: {miss}")
PYEOF
        logs=()
        for v in all cut; do
          [ -s "${kf}_$v.txt" ] || continue
          sel=$(python3 $TM/tm_items.py $SD/$v.txt --keys "${kf}_$v.txt" --split 1 | cut -f2)
          P2_VR_ROW=$VR_ROW bash $TM/tm_item.sh "$EMIT/tm-$v" "$SD/$v.txt" "$sel" "$d/probe_${g}_$v.log" "$d/p2-offline" || exit 1
          logs+=("$d/probe_${g}_$v.log")
        done
        exec python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$g" "${logs[@]}" ;;
esac
log=$d/probe_$g.log
P2_VR_ROW=$VR_ROW bash $TM/tm_item.sh "$EMIT/tm-$v" "$SD/$v.txt" "$sel" "$log" "$d/p2-offline" || exit 1
python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$g" "$log"
