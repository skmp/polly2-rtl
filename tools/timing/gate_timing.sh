#!/bin/bash
# gate_timing.sh: the MT0 timing harness gate and its companions (PLAN MT0, 1.5; conventions.md 7.6), run by make
# timing-harness / timing-harness-mutants / timing-fit / timing-report.
#
#   tools/timing/gate_timing.sh [--mutants | --fit | --report | --stage <T> | --fit-stage <T>]
#
#   quick (timing-harness)   p2-offline; the timemeas PC emission (dreamcast-tests: make -C pvr-tests/timemeas emit, main.c
#                  TM_EMIT, PLAN 5 D7) into build/timing/emit; the streams of the variants all and cut; then on one queue
#                  (PLAN 0 rule 8): the gate's scenes of `all` (bgonly, wout, clip, zk), the cut variant's cut / cutn
#                  scenes, the order variant whole (live: its pixels are read back) with the palette clock through
#                  P2_TIMED_WRITES (tools/timing/tm_order_writes.py); each item p2-offline with the timing tap (P2_TIMING)
#                  under tb/timing/k.txt's VRAM configuration (P2_VR_ROW). Then the checks of tb/timing/gate.txt, groups
#                  wout and cut (tools/timing/gate_timing.py: 0 <= console - (rtl + K) <= 14, slopes within 0.1 clk an
#                  object, single differences within 5); the order run as the console's log (tools/timing/tm_log.py) read
#                  by dreamcast-tests' order.py --fit (it must run: the palette clock end to end; its numbers are
#                  reported, MT3's); the races lists' consistency (tools/timing/races_check.py: tb/timing/races_*.txt
#                  against docs/probes.txt); the table of the gate's scenes (reported)
#   --mutants (timing-harness-mutants)  tools/gate/mutants.py on tb/timing/mutants.txt (the cutter +1 clk a run must fail
#                  the cut checks; the 888 write-out a pixel in two clocks must fail the wout checks)
#   --fit (timing-fit)   the fits, once (PLAN 0 rule 6): VR_ROW over TIMING_FIT_ROWS (4 .. 16) on gate.txt's fitdiff
#                  (clip 0 against clip 4: the 0888 write-out's per-line excess), the least |error| (the lower on a tie);
#                  then K on gate.txt's fit scene at that VR_ROW; writes tb/timing/k.txt (record the derivation in
#                  docs/timing.md 11)
#   --report (timing-report)   every timed scene: the variants all (cut into items, tools/timing/tm_items.py), cut, order,
#                  setupk, sortoff on one queue; each variant's console-format log (build/timing/report/<variant>.log,
#                  analyze.py's and order.py's input) and detail (.tsv); the table console against RTL of every scene
#                  (build/timing/report/table.txt, gate_timing.py --table) and its summary; analyze.py on the RTL's log
#                  of `all` (build/timing/report/analyze.txt); the *_races tests on the RTL (run2.sh off with p2-offline)
#                  and races_check.py --run on them: every listed expected miss still a miss, every other deterministic
#                  cell the console's (the one part of the report that fails it). Otherwise reported, not gated (PLAN
#                  MT0: the starting table for MT1)
#
#   --stage <T> (make timing T=<T>, gate timing-<T>; MT1: T=isp, MT2: T=ispq)   the checks of tb/timing/gate.txt's group
#                  <T> (PLAN 1.5: slopes within 0.1 clk an object, single differences within 5, 0 .. 14 where an abs check
#                  is listed; MT2's runs left within gate_timing.py's RUNS; r<kind> lines reported, not gated) on the
#                  scenes they name: each from the stream that has it (`all`, else `cut`: MT2's cut / cutn scenes;
#                  tm_items.py --keys), cut into TIMING_STAGE_SPLIT (16) items a stream on one queue; the table of those
#                  scenes (reported)
#   --stage order (make timing T=order, gate timing-order; MT3)   the palette clock variants tb/timing/order.txt names, each
#                  live into p2-offline with the palette writes, as the console's log (tm_log.py), then
#                  tools/timing/gate_order.py: the shading order against the console's archived logs (gated: the window's
#                  order on the TM_ORDER scenes without an early drain, runs 38 / 39 / 41; reported: the early drains, the
#                  SPAN_SORT_CFG overrides, the sorter off, the end of render; docs/timing.md 14, PLAN D15)
#   --stage-mutants <T> (make timing-mutants T=<T>)   tools/gate/mutants.py on tb/timing/mutants_<T>.txt (MT1: each of the
#                  stage's mechanisms taken away must fail its checks; the probe tools/timing/timing_probe.sh <T>)
#   --fit-stage <T> (make timing-fit T=<T>)   the stage's fits, once (PLAN 0 rule 6): T=isp: MV_GAP (p2_isp_raster) on
#                  gate.txt's group-isp fitdiff (the 2-triangle volume: mvn 0 2 1 0 - mvn 0 1 1 0), p2-offline built with
#                  MV_GAP over TIMING_FIT_MVGAP (0 1 2 3) from copies of rtl/v1 (RTLV1, P2OFF_OBJDIR under
#                  build/timing/fit-isp/), the least |error| (the lower on a tie); FAILS unless the RTL's MV_GAP is it.
#                  T=ispq (MT2): RUNQ_N (p2_pkg P2_RUNQ_N) x PXQ_PIX (p2_tsp_pkg P2_PXQ_PIX) over TIMING_FIT_RUNQ x
#                  TIMING_FIT_PXQ, then PXQ_RUNS over TIMING_FIT_PXQR (MT2 round 2; a tie keeps the RTL's), on gate.txt's
#                  group-ispq fitruns lines (the runs left at 32 / 16 / 8 pixels a run; the rfitruns point printed), the
#                  least sum of squares (the lower RUNQ_N, then PXQ_PIX, on a tie); FAILS unless the RTL's values are it
# Ends with "<gate>: PASS" or "<gate>: FAIL"; build/gate/<gate>/summary.txt with the revision header, each step's line
# and the time line (tools/gate/lib.sh). Environment: TIMING_J (the queue's slots, P2_J), TIMING_MUT_NJOBS (each mutant
# build's make -j, 4), TIMING_ITEM_SECS (the report's item size, 60), TIMING_FIT_ROWS.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
mode=${1:-quick}
stage=${2:-}
case "$mode" in
  quick)     gate=timing-harness ;;
  --mutants) gate=timing-harness-mutants ;;
  --fit)     gate=timing-fit ;;
  --report)  gate=timing-report ;;
  --stage)   [ -n "$stage" ] || { echo "gate_timing.sh --stage <T>"; exit 2; }; gate=timing-$stage ;;
  --stage-mutants) [ -f "tb/timing/mutants_$stage.txt" ] || { echo "gate_timing.sh --stage-mutants <T>: no tb/timing/mutants_<T>.txt"; exit 2; }
             gate=timing-$stage-mutants ;;
  --fit-stage) [ "$stage" = isp ] || [ "$stage" = ispq ] || { echo "gate_timing.sh --fit-stage isp | ispq (the stages with a fit)"; exit 2; }
             gate=timing-fit-$stage ;;
  *)         echo "usage: gate_timing.sh [--mutants | --fit | --report | --stage <T> | --fit-stage <T>]"; exit 2 ;;
esac
. "$HERE/../gate/lib.sh"
J=${TIMING_J:-$P2_J}
note() { GATE_LINES+=("    $1"); echo "    $1"; }
TB=build/timing
EMIT=$P2_ROOT/$TB/emit
SD=$P2_ROOT/$TB/streams
TM=tools/timing
P2OFF=$P2_ROOT/build/p2-offline/p2-offline
VR_ROW=$(python3 -c "import sys; sys.path.insert(0, '$P2_ROOT/$TM'); import tmlib; print(int(tmlib.read_cfg('VR_ROW')))")
K=$(python3 -c "import sys; sys.path.insert(0, '$P2_ROOT/$TM'); import tmlib; print(tmlib.read_k())")

gate_begin "$gate"
note "timing configuration (tb/timing/k.txt): VR_ROW $VR_ROW, K $K"
gate_step build-p2-offline $MAKE -s NJOBS="$J" p2-offline
gate_step build-emission   $MAKE -s -C "$DCTESTS/pvr-tests/timemeas" emit EMIT="$EMIT"
mkdir -p "$SD"
gate_step streams bash -c "set -e
  '$EMIT/tm-all' '$SD/rb' > '$SD/all.txt'; '$EMIT/tm-cut' '$SD/rb' > '$SD/cut.txt'
  ! grep -q readback '$SD/all.txt' '$SD/cut.txt'
  echo \"streams: all \$(grep -c '^echo T ' '$SD/all.txt') T lines, cut \$(grep -c '^echo T ' '$SD/cut.txt')\""
note "$(tail -1 "$GATE_DIR/streams.log")"
items=$GATE_DIR/items.txt
: > "$items"
L=$GATE_DIR/runs

if [ "$mode" = --stage-mutants ]; then
  gate_mutants mutants tb/timing/mutants_$stage.txt --njobs "${TIMING_MUT_NJOBS:-4}"
  gate_end
fi

if [ "$mode" = --mutants ]; then
  # the probes read the cut stream and the all stream from build/timing/streams
  gate_mutants mutants      tb/timing/mutants.txt      --njobs "${TIMING_MUT_NJOBS:-4}"
  gate_mutants mutants-wout tb/timing/mutants_wout.txt --njobs "${TIMING_MUT_NJOBS:-4}"
  gate_end
fi

if [ "$mode" = --fit ]; then
  sel=$(python3 $TM/tm_items.py "$SD/all.txt" --match '^(clip [04] 0 0 0|bgonly 0 0 0 0)$' --split 1 | cut -f2)
  for v in ${TIMING_FIT_ROWS:-4 5 6 7 8 9 10 11 12 13 14 15 16}; do
    gate_item "$items" vrrow "$v" 15 1 tb "runs/vrrow_$v.log" env P2_VR_ROW="$v" bash $TM/tm_item.sh \
      "$EMIT/tm-all" "$SD/all.txt" "$sel" "$L/vrrow_$v.log"
  done
  gate_queue queue "$items"
  best="" be=""
  for v in ${TIMING_FIT_ROWS:-4 5 6 7 8 9 10 11 12 13 14 15 16}; do
    e=$(python3 $TM/gate_timing.py --spec tb/timing/gate.txt --fitdiff "$L/vrrow_$v.log" 2>&1 | tail -1)
    note "VR_ROW $v: $e"
    err=$(echo "$e" | awk '{ print ($NF < 0 ? -$NF : $NF) }')
    if [ -z "$be" ] || awk -v a="$err" -v b="$be" 'BEGIN { exit !(a < b) }'; then best=$v; be=$err; fi
  done
  [ -n "$best" ] || { GATE_LINES+=("fit: no VR_ROW: FAIL"); GATE_FAILED=1; gate_end; }
  gate_step fit-k python3 $TM/gate_timing.py --spec tb/timing/gate.txt --fit "$L/vrrow_$best.log"
  while IFS= read -r l; do note "$l"; done < "$GATE_DIR/fit-k.log"
  newk=$(awk '$1 == "K" { print $2 }' "$GATE_DIR/fit-k.log")
  if [ -n "$newk" ]; then
    {
      echo "# tb/timing/k.txt: the timing configuration (PLAN 1.5, MT0; docs/timing.md 11), written by make timing-fit, read by"
      echo "# tools/timing (tmlib.read_cfg) and the timing gates. Each value is fitted once and never adjusted per scene."
      echo "# VR_ROW: the least |rtl - console| of clip 0 - clip 4 (the 0888 write-out's per-line excess, tb/timing/gate.txt"
      echo "# fitdiff) over VR_ROW ${TIMING_FIT_ROWS:-4 .. 16}: error $be clk; K: $(grep '^fit: K' "$GATE_DIR/fit-k.log" | sed 's/^fit: //')"
      echo "VR_ROW $best"
      echo "K $newk"
    } > tb/timing/k.txt
    note "written tb/timing/k.txt: VR_ROW $best, K $newk"
  else
    GATE_LINES+=("fit: no K: FAIL"); GATE_FAILED=1
  fi
  gate_end
fi

run_item() {    # run_item <group> <id> <estimate> <variant> <stream|-> <renders> [env ...]
  local g=$1 id=$2 est=$3 v=$4 st=$5 r=$6; shift 6
  gate_item "$items" "$g" "$id" "$est" 1 tb "runs/$v-$id.log" env P2_VR_ROW="$VR_ROW" "$@" bash $TM/tm_item.sh \
    "$EMIT/tm-$v" "$st" "$r" "$L/$v-$id.log"
}

# the scenes a group's checks name (every key of its lines), for tm_items.py --keys
group_keys() {  # group_keys <group> <out file>
  python3 - "$1" > "$2" <<'PYEOF'
import re, sys
g = sys.argv[1]
keys = []
for raw in open("tb/timing/gate.txt"):
    raw = raw.split("#")[0].strip()
    if not raw:
        continue
    f = [x.strip() for x in raw.split("|")]
    if f[0] != g:
        continue
    if f[1] == "rhidden":       # MT2: table 24's scenes, <what> <a> <L> <pass> 0 for L 0, 4, 8 and the listed ones
        what = f[3].split()
        for L in sorted({0, 4, 8} | {int(x) for x in f[4].split()}):
            for ps in (0, 1):
                k = f"{what[0]} {what[1]} {L} {ps} 0"
                if k not in keys:
                    keys.append(k)
        continue
    for t in (f[4:] if f[1] in ("runs", "rruns", "fitruns", "rfitruns") else f[3:]):
        t = t.split("=", 1)[1] if re.match(r"^[0-9.]+ *=", t) else t
        for k in t.split(" - "):
            k = " ".join(k.split())
            if k and k not in keys:
                keys.append(k)
print("\n".join(keys))
PYEOF
}

# the keys of a group's checks split by the stream that has them (all, else cut): <out dir>/keys_all.txt, keys_cut.txt; a
# key in neither fails the step
stage_keys() {  # stage_keys <keys file> <streams dir> <out dir>
  gate_step keys-split python3 - "$1" "$2" "$3" <<'PYEOF'
import os, sys
sys.path.insert(0, "tools/timing")
import tmlib
kf, sd, od = sys.argv[1:4]
have = {v: {s["key"] for s in tmlib.index_stream(os.path.join(sd, v + ".txt")) if s["n"]} for v in ("all", "cut")}
out = {"all": [], "cut": []}
bad = []
for k in (l.strip() for l in open(kf)):
    if not k:
        continue
    v = "all" if k in have["all"] else "cut" if k in have["cut"] else None
    (out[v] if v else bad).append(k)
for v in out:
    open(os.path.join(od, f"keys_{v}.txt"), "w").write("".join(k + "\n" for k in out[v]))
print(f"keys: {len(out['all'])} in the all stream, {len(out['cut'])} in the cut stream" + (f"; not in either: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
PYEOF
}

if [ "$mode" = --fit-stage ] && [ "$stage" = ispq ]; then
  # RUNQ_N, PXQ_PIX, PXQ_RUNS (T=ispq, MT2): p2-offline from a copy of rtl/v1 with p2_pkg's P2_RUNQ_N and p2_tsp_pkg's
  # P2_PXQ_PIX / P2_PXQ_RUNS set. First RUNQ_N x PXQ_PIX over the grid TIMING_FIT_RUNQ x TIMING_FIT_PXQ (PXQ_RUNS the
  # RTL's); each point's runs left at gate.txt's group-ispq fitruns lines (analyze.py table 27 on the RTL's clocks against
  # the console's: 32 / 16 / 8 pixels a run); the least sum of squares (the lower RUNQ_N, then the lower PXQ_PIX on a tie).
  # Then PXQ_RUNS over TIMING_FIT_PXQR at that point (MT2 round 2: the PLAN row fits it): the least sum; on a tie (a flat
  # stretch: PXQ_RUNS binds only below the runs the pixel credits allow) the RTL's value if it is in the tie, else the
  # lowest. The fourth planned point (gate.txt's rfitruns: 32 columns of 1x32, 476) is printed with each point and the sum
  # over all four, never fitted on (docs/timing.md 13.3: it is set-up bound in the RTL until MT4 / MT5, and with it in
  # the sum the fit runs to the grid's edge). FAILS unless the RTL's values are the fit's.
  FD=$P2_ROOT/$TB/fit-$stage
  rm -rf "$FD" && mkdir -p "$FD"
  rtl_r=$(sed -n 's/^ *localparam int P2_RUNQ_N = \([0-9]*\);.*/\1/p' rtl/v1/pkg/p2_pkg.sv)
  rtl_p=$(sed -n 's/^ *localparam int P2_PXQ_PIX *= \([0-9]*\);.*/\1/p' rtl/v1/pkg/p2_tsp_pkg.sv)
  rtl_n=$(sed -n 's/^ *localparam int P2_PXQ_RUNS *= \([0-9]*\);.*/\1/p' rtl/v1/pkg/p2_tsp_pkg.sv)
  python3 - "$stage" > "$FD/keys.txt" <<'PYEOF'
import sys
for raw in open("tb/timing/gate.txt"):
    raw = raw.split("#")[0].strip()
    f = [x.strip() for x in raw.split("|")] if raw else []
    if len(f) == 6 and f[0] == sys.argv[1] and f[1] in ("fitruns", "rfitruns"):
        print(" ".join(f[4].split()))
        print(" ".join(f[5].split()))
PYEOF
  sel=$(python3 $TM/tm_items.py "$SD/all.txt" --keys "$FD/keys.txt" --split 1 | cut -f2)
  RG=${TIMING_FIT_RUNQ:-$(seq -s ' ' 298 312)}
  PG=${TIMING_FIT_PXQ:-128 160 192 224 256 288}
  NG=${TIMING_FIT_PXQR:-8 16 24 32 48 64 128}
  for r in $RG; do for p in $PG; do
    gate_item "$items" runq "$r-$p" 240 4 tb "runs/runq_$r-$p.log" env VR_ROW="$VR_ROW" bash $TM/fit_variant.sh \
      "RUNQ_N=$r,PXQ_PIX=$p,PXQ_RUNS=$rtl_n" "${FD#$P2_ROOT/}/g$r-$p" "$sel" "$L/runq_$r-$p.log"
  done; done
  gate_queue queue "$items"
  pnote() {   # pnote <label> <fit file>
    note "$1: $(grep '^fitruns ' "$2" | sed 's/ (lead.*//; s/^fitruns //' | awk '{ printf "%s%s", (NR > 1 ? "; " : ""), $0 }'); sum of squares $(tail -1 "$2" | awk '{ print $NF }') ($(grep '^rfitruns ' "$2" | sed -n 's/^rfitruns ispq \([0-9]*\) 32 0 0 .*error \([-+0-9.]*\).*/reported point ispq \1: error \2/p' | head -1); all four $(grep '^rfitruns: ' "$2" | awk '{ print $NF }'))"
  }
  best="" be=""
  for r in $RG; do for p in $PG; do
    python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$stage" --fitruns "$L/runq_$r-$p.log" > "$FD/fit_$r-$p.txt" 2>&1
    e=$(tail -1 "$FD/fit_$r-$p.txt" | awk '{ print $NF }')
    pnote "RUNQ_N $r PXQ_PIX $p" "$FD/fit_$r-$p.txt"
    case "$e" in ''|*[!0-9.]*) continue ;; esac
    if [ -z "$be" ] || awk -v a="$e" -v b="$be" 'BEGIN { exit !(a < b) }'; then best="$r $p"; be=$e; fi
  done; done
  note "fit: RUNQ_N ${best% *} PXQ_PIX ${best#* } (sum of squares $be); the RTL's (rtl/v1/pkg): RUNQ_N $rtl_r PXQ_PIX $rtl_p"
  [ -n "$best" ] && [ "$best" = "$rtl_r $rtl_p" ] || { GATE_LINES+=("fit: the RTL's RUNQ_N $rtl_r PXQ_PIX $rtl_p are not the fit's $best: FAIL"); GATE_FAILED=1; }
  if [ -n "$best" ]; then
    # PXQ_RUNS at the fitted RUNQ_N / PXQ_PIX (a second queue)
    br=${best% *} bp=${best#* }
    items2=$GATE_DIR/items_pxqr.txt
    : > "$items2"
    for n in $NG; do
      gate_item "$items2" pxqr "$n" 240 4 tb "runs/pxqr_$n.log" env VR_ROW="$VR_ROW" bash $TM/fit_variant.sh \
        "RUNQ_N=$br,PXQ_PIX=$bp,PXQ_RUNS=$n" "${FD#$P2_ROOT/}/n$n" "$sel" "$L/pxqr_$n.log"
    done
    gate_queue queue-pxqr "$items2"
    bn="" bne="" tie=""
    for n in $NG; do
      python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$stage" --fitruns "$L/pxqr_$n.log" > "$FD/fitn_$n.txt" 2>&1
      e=$(tail -1 "$FD/fitn_$n.txt" | awk '{ print $NF }')
      pnote "PXQ_RUNS $n" "$FD/fitn_$n.txt"
      case "$e" in ''|*[!0-9.]*) continue ;; esac
      if [ -z "$bne" ] || awk -v a="$e" -v b="$bne" 'BEGIN { exit !(a < b - 1e-6) }'; then bn=$n; bne=$e; tie=$n
      elif awk -v a="$e" -v b="$bne" 'BEGIN { exit !(a <= b + 1e-6) }'; then tie="$tie $n"; fi
    done
    case " $tie " in *" $rtl_n "*) bn=$rtl_n ;; esac
    note "fit: PXQ_RUNS $bn (sum of squares $bne; tied at ${tie// /, }: the lowest of them is where the pixel queue's runs stop binding); the RTL's: PXQ_RUNS $rtl_n"
    [ "$bn" = "$rtl_n" ] || { GATE_LINES+=("fit: the RTL's PXQ_RUNS $rtl_n is not the fit's $bn: FAIL"); GATE_FAILED=1; }
  fi
  gate_end
fi

if [ "$mode" = --fit-stage ]; then
  # MV_GAP (T=isp): p2-offline from a copy of rtl/v1 with p2_isp_raster's MV_GAP set, the fitdiff scenes on each
  FD=$P2_ROOT/$TB/fit-$stage
  rm -rf "$FD" && mkdir -p "$FD"
  rtl_gap=$(sed -n 's/^ *localparam int MV_GAP = \([0-9]*\);.*/\1/p' rtl/v1/isp/p2_isp_raster.sv)
  python3 - "$stage" > "$FD/keys.txt" <<'PYEOF'
import sys
for raw in open("tb/timing/gate.txt"):
    raw = raw.split("#")[0].strip()
    f = [x.strip() for x in raw.split("|")] if raw else []
    if len(f) == 4 and f[0] == sys.argv[1] and f[1] == "fitdiff":
        print("\n".join(" ".join(k.split()) for k in f[3].split(" - ")))
PYEOF
  sel=$(python3 $TM/tm_items.py "$SD/all.txt" --keys "$FD/keys.txt" --split 1 | cut -f2)
  for v in ${TIMING_FIT_MVGAP:-0 1 2 3}; do
    gate_item "$items" mvgap "$v" 120 4 tb "runs/mvgap_$v.log" env VR_ROW="$VR_ROW" bash $TM/fit_variant.sh "MV_GAP=$v" \
      "${FD#$P2_ROOT/}/g$v" "$sel" "$L/mvgap_$v.log"
  done
  gate_queue queue "$items"
  best="" be=""
  for v in ${TIMING_FIT_MVGAP:-0 1 2 3}; do
    e=$(python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$stage" --fitdiff "$L/mvgap_$v.log" 2>&1 | tail -1)
    note "MV_GAP $v: $e"
    err=$(echo "$e" | awk '{ print ($NF < 0 ? -$NF : $NF) }')
    if [ -z "$be" ] || awk -v a="$err" -v b="$be" 'BEGIN { exit !(a < b) }'; then best=$v; be=$err; fi
  done
  note "fit: MV_GAP $best (error $be); the RTL's (rtl/v1/isp/p2_isp_raster.sv): $rtl_gap"
  [ -n "$best" ] && [ "$best" = "$rtl_gap" ] || { GATE_LINES+=("fit: the RTL's MV_GAP $rtl_gap is not the fit's $best: FAIL"); GATE_FAILED=1; }
  gate_end
fi

if [ "$mode" = --stage ] && [ "$stage" = order ]; then
  # MT3 (PLAN MT3, D15; docs/timing.md 14): the palette clock variants, each live into p2-offline with the palette writes
  # (P2_TIMED_WRITES, tools/timing/tm_order_writes.py), as the console's log (tm_log.py), then tools/timing/gate_order.py on
  # tb/timing/order.txt: gated the window's order on the TM_ORDER scenes against runs 38 / 39 / 41; reported the early
  # drains, the SPAN_SORT_CFG overrides' single runs, the sorter off, and each scene's end of render
  PAL=$P2_ROOT/$TB/palette_writes.txt
  gate_step palette-writes bash -c "python3 $TM/tm_order_writes.py > '$PAL'"
  note "$(grep -h 'one every' "$GATE_DIR/palette-writes.log")"
  OV=$(awk -F'|' '!/^ *#/ && NF >= 6 { gsub(/ /, "", $2); print $2 }' tb/timing/order.txt | sort -u)
  for v in $OV; do
    [ -x "$EMIT/tm-$v" ] || { GATE_LINES+=("no emission $EMIT/tm-$v: FAIL"); GATE_FAILED=1; gate_end; }
    run_item order "$v" 10 "$v" - 'match:^order ' P2_TIMED_WRITES="$PAL"
  done
  gate_queue queue "$items"
  args=()
  for v in $OV; do
    gate_step "log-$v" bash -c "python3 $TM/tm_log.py '$L/$v-$v.log' > '$GATE_DIR/$v.log'"
    args+=("$v=$GATE_DIR/$v.log")
  done
  gate_step checks python3 $TM/gate_order.py --spec tb/timing/order.txt "${args[@]}"
  while IFS= read -r l; do note "$l"; done < <(grep -E '^order: (total|[0-9]+ checks)|FAIL$' "$GATE_DIR/checks.log")
  note "the checks: build/gate/timing-order/checks.log; the RTL's logs: build/gate/timing-order/<variant>.log"
  gate_end
fi

if [ "$mode" = --stage ]; then
  KF=$GATE_DIR/keys.txt
  group_keys "$stage" "$KF"
  [ -s "$KF" ] || { GATE_LINES+=("no checks of group $stage in tb/timing/gate.txt: FAIL"); GATE_FAILED=1; gate_end; }
  note "group $stage: $(grep -c . "$KF") scenes, $(grep -c "^$stage *|" tb/timing/gate.txt) lines of tb/timing/gate.txt"
  # MT2: a group's scenes may lie in the cut variant's stream too (cut, cutn); each key goes to the stream that has it
  stage_keys "$KF" "$SD" "$GATE_DIR"
  for v in all cut; do
    [ -s "$GATE_DIR/keys_$v.txt" ] || continue
    while IFS=$'\t' read -r id r est n; do
      run_item "$stage" "$id" "$est" "$v" "$SD/$v.txt" "$r"
    done < <(python3 $TM/tm_items.py "$SD/$v.txt" --keys "$GATE_DIR/keys_$v.txt" --split "${TIMING_STAGE_SPLIT:-16}")
  done
  gate_queue queue "$items"
  gate_step checks python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups "$stage" $(ls "$L"/all-*.log "$L"/cut-*.log 2>/dev/null)
  while IFS= read -r l; do note "$l"; done < <(grep -v ': PASS$' "$GATE_DIR/checks.log" | grep -v '^timing: [0-9]')
  note "$(grep '^timing: [0-9]' "$GATE_DIR/checks.log")"
  gate_step table python3 $TM/gate_timing.py --table "$GATE_DIR/table.txt" $(ls "$L"/all-*.log "$L"/cut-*.log 2>/dev/null)
  while IFS= read -r l; do note "$l"; done < <(tail -1 "$GATE_DIR/table.log")
  gate_end
fi

PAL=$P2_ROOT/$TB/palette_writes.txt
gate_step palette-writes bash -c "python3 $TM/tm_order_writes.py > '$PAL'"
note "$(grep -h 'one every' "$GATE_DIR/palette-writes.log")"

if [ "$mode" = --report ]; then
  OUT=$P2_ROOT/$TB/report
  rm -rf "$OUT" && mkdir -p "$OUT"
  while IFS=$'\t' read -r id r est n; do
    run_item all "$id" "$est" all "$SD/all.txt" "$r"
  done < <(python3 $TM/tm_items.py "$SD/all.txt" --item-secs "${TIMING_ITEM_SECS:-60}")
  run_item cut all 40 cut "$SD/cut.txt" all
  for v in order setupk sortoff; do run_item "$v" all 30 "$v" - 'match:^order ' P2_TIMED_WRITES="$PAL"; done
  # the *_races tests on the RTL (dreamcast-tests run2.sh off with p2-offline, conventions.md 7.4.1), one item a test
  for t in accbuf_races blendpos_races keepz_races ptchunkcarry_races ptchunkrun_races; do
    gate_item "$items" races "$t" 60 1 step "runs/races-$t.log" bash $TM/races_run.sh "$t" "$OUT/races" "$VR_ROW"
  done
  gate_queue queue "$items"
  for v in all cut order setupk sortoff; do
    gate_step "log-$v" bash -c "python3 $TM/tm_log.py --detail '$OUT/$v.tsv' $L/$v-*.log > '$OUT/$v.log'"
  done
  gate_step table python3 $TM/gate_timing.py --table "$OUT/table.txt" $L/all-*.log $L/cut-*.log
  while IFS= read -r l; do note "$l"; done < "$GATE_DIR/table.log"
  gate_step analyze bash -c "mkdir -p '$OUT/an' && cp '$OUT/all.log' '$OUT/an/timemeas_run1.log' &&
    python3 -B '$DCTESTS/pvr-tests/timemeas/analyze.py' '$OUT/an' > '$OUT/analyze.txt' 2>&1; echo \"analyze.py exit \$?: \$(wc -l < '$OUT/analyze.txt') lines\""
  note "$(tail -1 "$GATE_DIR/analyze.log")"
  gate_step order-fit bash -c "python3 -B '$DCTESTS/pvr-tests/timemeas/order.py' --fit '$OUT/order.log' > '$OUT/order_fit.txt'"
  note "order.py --fit on the RTL's order run: $(tail -1 "$OUT/order_fit.txt")"
  gate_step races python3 $TM/races_check.py --run "$OUT/races"
  note "$(tail -1 "$GATE_DIR/races.log")"
  note "report: build/timing/report/ (table.txt, <variant>.log / .tsv, analyze.txt, order_fit.txt, races/)"
  gate_end
fi

# quick: the gate's scenes
sel=$(python3 $TM/tm_items.py "$SD/all.txt" --match '^(bgonly 0 0 0 0|wout [0-6] [18] 0 0|clip [0-4] 0 0 0|zk [0-9]+ 0 0 0)$' --split 1 | cut -f2)
run_item wout scenes 30 all "$SD/all.txt" "$sel"
sel=$(python3 $TM/tm_items.py "$SD/cut.txt" --match '^cut' --split 1 | cut -f2)
run_item cut scenes 15 cut "$SD/cut.txt" "$sel"
run_item order all 20 order - 'match:^order ' P2_TIMED_WRITES="$PAL"
gate_queue queue "$items"
gate_step checks python3 $TM/gate_timing.py --spec tb/timing/gate.txt --groups wout,cut "$L"/all-scenes.log "$L"/cut-scenes.log
while IFS= read -r l; do note "$l"; done < <(grep -v ': PASS$' "$GATE_DIR/checks.log" | grep -v '^timing: [0-9]')
note "$(grep '^timing: [0-9]' "$GATE_DIR/checks.log")"
gate_step order-clock bash -c "python3 $TM/tm_log.py '$L/order-all.log' > '$GATE_DIR/order_rtl.log' &&
  python3 -B '$DCTESTS/pvr-tests/timemeas/order.py' --fit '$GATE_DIR/order_rtl.log' > '$GATE_DIR/order_fit.txt' &&
  echo \"order: \$(grep -c '^O ' '$GATE_DIR/order_rtl.log') palette clock scenes, \$(grep -c '^R ' '$GATE_DIR/order_rtl.log') lines read back; order.py --fit: \$(tail -1 '$GATE_DIR/order_fit.txt')\""
note "$(tail -1 "$GATE_DIR/order-clock.log")"
gate_step races-lists python3 $TM/races_check.py
note "$(tail -1 "$GATE_DIR/races-lists.log")"
gate_step table python3 $TM/gate_timing.py --table "$GATE_DIR/table.txt" "$L"/all-scenes.log "$L"/cut-scenes.log
while IFS= read -r l; do note "$l"; done < <(tail -1 "$GATE_DIR/table.log")
gate_end
