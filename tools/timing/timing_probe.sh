#!/bin/bash
# timing_probe.sh: the timing harness's mutant probe (tb/timing/mutants.txt, make timing-harness-mutants): make
# p2-offline-tprobe copies it beside p2-offline in the object folder (tools/gate/mutants.py runs a probe from there, in the
# repository's root):
#   <object folder>/timing_probe <group>       the group's scenes (cut: the cut variant's cut / cutn; wout: the gate's
#                                              scenes of `all`; any other group (isp MT1, ispq MT2): the scenes the
#                                              group's gated checks name, from the all stream or else the cut one)
#                                              through that p2-offline under tb/timing/k.txt's VRAM
#                                              configuration, then tools/timing/gate_timing.py --groups <group>
#   <object folder>/timing_probe setup        MT4: as any group (the gated checks of group setup, from the all, cut, span2 or
#                                              t7b stream), then T6's sort-off palette clock scenes (live) and
#                                              tools/timing/gate_setup.py's gated lines, and the D19 probe's sort-off
#                                              palette clock scenes, family 4 (the order's pixels) in every SPAN_SORT_CFG,
#                                              families 1, 2, 3, 5 with 0x10101, the gated look-ahead cells and the
#                                              sprite cells (d19s, D21 (a)), tools/timing/gate_d19.py's; K-OWN's
#                                              probes TM_D20 and TM_D20B (live), tools/timing/gate_kown.py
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
    if len(f) < 4 or f[0] != g or f[1] in ("rabs", "rdiff", "rslope", "rmdiff", "rruns", "rhidden", "rfitruns", "rper", "fit", "fitdiff", "fitruns", "fitper"):
        continue
    ts = f[4:] if f[1] in ("runs", "per") else f[3:]
    for t in ts:
        t = t.split("=", 1)[1] if re.match(r"^[0-9.]+ *=", t) else t
        for k in re.split(r" [-+] ", t):
            k = " ".join(k.split())
            if k and k not in keys:
                keys.append(k)
if not keys:
    sys.exit(f"timing_probe: no gated check of group {g}")
VS = ("all", "cut", "span2", "t7b")
have = {v: {s["key"] for s in tmlib.index_stream(os.path.join(sd, v + ".txt")) if s["n"]} for v in VS}
first = {k: next((v for v in VS if k in have[v]), None) for k in keys}
for v in VS:
    open(f"{kf}_{v}.txt", "w").write("".join(k + "\n" for k in keys if first[k] == v))
miss = [k for k in keys if first[k] is None]
if miss:
    sys.exit(f"timing_probe: not in a stream: {miss}")
PYEOF
        logs=()
        for v in all cut span2 t7b; do
          [ -s "${kf}_$v.txt" ] || continue
          sel=$(python3 $TM/tm_items.py $SD/$v.txt --keys "${kf}_$v.txt" --split 1 | cut -f2)
          P2_VR_ROW=$VR_ROW bash $TM/tm_item.sh "$EMIT/tm-$v" "$SD/$v.txt" "$sel" "$d/probe_${g}_$v.log" "$d/p2-offline" || exit 1
          logs+=("$d/probe_${g}_$v.log")
        done
        if [ "$g" = setup ]; then
          # MT4: also T6's store checks (tools/timing/gate_setup.py's gated lines) on the sort-off palette clock scenes
          python3 $TM/tm_order_writes.py > "$d/probe_setup_pal.txt" 2>/dev/null || exit 1
          P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_setup_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-setupk2-sort0" - 'match:^order ' \
            "$d/probe_setup_t6_run.log" "$d/p2-offline" || exit 1
          python3 $TM/tm_log.py "$d/probe_setup_t6_run.log" > "$d/probe_setup_t6.log" || exit 1
          # MT4 after D19 (c): the D19 probe's sort-off palette clock families (live) and its look-ahead cells that
          # tools/timing/gate_d19.py gates (d19a 0x101, b 0 / 1, u 0-2, N >= 16), then gate_d19.py's gated lines
          [ -s "$d/probe_d19t.txt" ] || "$EMIT/tm-d19t" "$d/probe_d19t_rb" > "$d/probe_d19t.txt" || exit 1
          # (D21 (a): with the sprite cells d19s, every one, for gate_d19.py's sprite / dcalcs checks; the block look-ahead
          # cells are D22's, reported)
          ta=$(python3 $TM/tm_items.py "$d/probe_d19t.txt" --match '^(d19a 0 (0|1|2|10|11|12) (16|20|24|28|32) [01]|d19s .*)$' --split 4 | cut -f2)
          i=0
          for sel in $ta; do
            P2_VR_ROW=$VR_ROW bash $TM/tm_item.sh "$EMIT/tm-d19t" "$d/probe_d19t.txt" "$sel" "$d/probe_d19t_$i.log" "$d/p2-offline" > /dev/null &
            i=$((i + 1))
          done
          P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_setup_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-d19o" - 'match:^d19 [0-9]{1,3} ' \
            "$d/probe_d19o_run.log" "$d/p2-offline" > /dev/null &
          # family 4 (the order's pixels) with SPAN_SORT_CFG 0x101 and 0x10101 too: the readers (K-OWN) and the stuck alpha
          # against the console (gate_d19.py's pixels)
          P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_setup_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-d19o" - \
            'match:^d19 [12]0(5[4-9]|6[0-6]|7[6-9]|80|83) ' "$d/probe_d19o_run12.log" "$d/p2-offline" > /dev/null &
          # families 1, 2, 3, 5 with 0x10101: no kept entry, so no hit overtakes a miss (gate_d19.py's bypass: bit 16)
          P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_setup_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-d19o" - \
            'match:^d19 20([0-4][0-9]|5[0-3]|6[7-9]|7[0-5]|8[12]) ' "$d/probe_d19o_run2.log" "$d/p2-offline" > /dev/null &
          # K-OWN (PLAN D20 (1), tools/timing/gate_kown.py): TM_D20 and TM_D20B live, against the console with refsw3-offline's
          # runs of the same emissions (build/timing/streams/kown-ref-*.log, written by make timing T=setup; else here)
          P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_setup_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-d20" - all \
            "$d/probe_d20_run.log" "$d/p2-offline" > /dev/null &
          P2_VR_ROW=$VR_ROW P2_TIMED_WRITES="$d/probe_setup_pal.txt" bash $TM/tm_item.sh "$EMIT/tm-d20b" - all \
            "$d/probe_d20b_run.log" "$d/p2-offline" > /dev/null &
          for v in d19o d20 d20b; do
            [ -s "$SD/kown-ref-$v.log" ] || bash $TM/kown_ref.sh "$EMIT/tm-$v" "$d/probe_kown_rb_$v" build/refsw3-offline/refsw3-offline \
              "$SD/kown-ref-$v.log" > /dev/null || exit 1
          done
          wait
          for f in "$d/probe_d19o_run.log" "$d/probe_d19o_run12.log" "$d/probe_d19o_run2.log" "$d/probe_d20_run.log" "$d/probe_d20b_run.log"; do
            tail -1 "$f" | grep -q ': PASS$' || exit 1
          done
          python3 $TM/tm_log.py "$d"/probe_d19t_[0-9]*.log > "$d/probe_d19t.log" || exit 1
          { python3 $TM/tm_log.py "$d/probe_d19o_run.log" && python3 $TM/tm_log.py "$d/probe_d19o_run12.log" &&
            python3 $TM/tm_log.py "$d/probe_d19o_run2.log"; } > "$d/probe_d19o.log" || exit 1
          python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$g" "${logs[@]}"
          st=$?
          python3 $TM/gate_setup.py --pal "$d/probe_setup_pal.txt" --only gate sort0="$d/probe_setup_t6.log" || st=1
          python3 $TM/gate_d19.py --only gate t="$d/probe_d19t.log" o="$d/probe_d19o.log" || st=1
          python3 $TM/tm_log.py "$d/probe_d20_run.log" > "$d/probe_d20.log" && python3 $TM/tm_log.py "$d/probe_d20b_run.log" > "$d/probe_d20b.log" || st=1
          python3 $TM/gate_kown.py --present-only d19="$d/probe_d19o.log,$SD/kown-ref-d19o.log" d20="$d/probe_d20.log,$SD/kown-ref-d20.log" \
            d20b="$d/probe_d20b.log,$SD/kown-ref-d20b.log" | grep -v '^    ' || st=1
          exit $st
        fi
        exec python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$g" "${logs[@]}" ;;
esac
log=$d/probe_$g.log
P2_VR_ROW=$VR_ROW bash $TM/tm_item.sh "$EMIT/tm-$v" "$SD/$v.txt" "$sel" "$log" "$d/p2-offline" || exit 1
python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$g" "$log"
