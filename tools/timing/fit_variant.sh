#!/bin/bash
# fit_variant.sh: one point of a stage fit (make timing-fit T=<stage>, tools/timing/gate_timing.sh --fit-stage): p2-offline
# built from a copy of rtl/v1 with the fitted parameters set, then the fit's scenes through it (tools/timing/tm_item.sh).
#
#   tools/timing/fit_variant.sh <name>=<value>[,<name>=<value>...] <folder, under the repository> <renders> <log> [variant]
#
# The names (where each lives in the copy): MV_GAP (isp/p2_isp_raster.sv, MT1), RUNQ_N (pkg/p2_pkg.sv P2_RUNQ_N, MT2),
# PXQ_PIX, PXQ_RUNS (pkg/p2_tsp_pkg.sv P2_PXQ_PIX / P2_PXQ_RUNS, MT2), SEQ_BASE, SEQ_TEX, SEQ_BUMP, SEQ_DCALC
# (pkg/p2_tsp_pkg.sv P2_TSP_SEQ_*, MT4). The packages are read from the copy (P2_PKG_SRC,
# TSP_PKG, ZW_DIR given to make: the core's file lists name rtl/v1/pkg). <variant>: the emission (all; cut; span2). Run from the
# repository's root; MAKE, VR_ROW from the environment (gate_timing.sh). The copy and the objects are removed after the
# run (the disk rule).
set -u
asg=$1 d=$2 sel=$3 log=$4 var=${5:-all}
rm -rf "$d" && mkdir -p "$d/obj"
cp -r rtl/v1 "$d/src"
IFS=, read -r -a kv <<< "$asg"
for x in "${kv[@]}"; do
  n=${x%%=*} v=${x#*=}
  case "$n" in
    MV_GAP)   f=isp/p2_isp_raster.sv; re="^\( *localparam int MV_GAP = \)[0-9]*;" ;;
    RUNQ_N)   f=pkg/p2_pkg.sv;        re="^\( *localparam int P2_RUNQ_N = \)[0-9]*;" ;;
    PXQ_PIX)  f=pkg/p2_tsp_pkg.sv;    re="^\( *localparam int P2_PXQ_PIX *= \)[0-9]*;" ;;
    PXQ_RUNS) f=pkg/p2_tsp_pkg.sv;    re="^\( *localparam int P2_PXQ_RUNS *= \)[0-9]*;" ;;
    SEQ_BASE|SEQ_TEX|SEQ_BUMP|SEQ_DCALC)
              f=pkg/p2_tsp_pkg.sv;    re="^\( *localparam int P2_TSP_$n *= \)[0-9]*;" ;;
    *) echo "fit_variant: unknown parameter $n: FAIL"; exit 2 ;;
  esac
  sed -i "s/$re/\1$v;/" "$d/src/$f"
  sed -n "s/$re/&/p" "$d/src/$f" | grep -q "= $v;" || { echo "fit_variant: $n not set to $v: FAIL"; exit 1; }
done
p=$d/src/pkg
${MAKE:-make} -s p2-offline RTLV1="$d/src" P2OFF_OBJDIR="$d/obj" NJOBS=4 \
  P2_PKG_SRC="$p/p2_hw_pkg.sv $p/p2_regs_pkg.sv $p/p2_pkg.sv $p/p2_zword_pkg.sv" TSP_PKG="$p/p2_tsp_pkg.sv" ZW_DIR="$p" \
  > "$d/build.log" 2>&1 || { tail -20 "$d/build.log"; echo "fit_variant: the build failed: FAIL"; exit 1; }
P2_VR_ROW=${VR_ROW:-10} bash tools/timing/tm_item.sh build/timing/emit/tm-$var build/timing/streams/$var.txt "$sel" "$log" \
  "$d/obj/p2-offline"
st=$?
rm -rf "$d/src" "$d/obj"
exit $st
