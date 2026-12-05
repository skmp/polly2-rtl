#!/bin/bash
# fit_variant.sh: one value of a stage fit (make timing-fit T=isp, tools/timing/gate_timing.sh --fit-stage): p2-offline built
# from a copy of rtl/v1 whose p2_isp_raster.sv has MV_GAP set, then the fit's scenes through it (tools/timing/tm_item.sh).
#
#   tools/timing/fit_variant.sh <MV_GAP> <folder, under the repository> <renders> <log>
# Run from the repository's root; MAKE, VR_ROW from the environment (gate_timing.sh). The copy and the objects are removed
# after the run (the disk rule).
set -u
v=$1 d=$2 sel=$3 log=$4
rm -rf "$d" && mkdir -p "$d/obj"
cp -r rtl/v1 "$d/src"
sed -i "s/^\( *localparam int MV_GAP = \)[0-9]*;/\1$v;/" "$d/src/isp/p2_isp_raster.sv"
grep -q "localparam int MV_GAP = $v;" "$d/src/isp/p2_isp_raster.sv" || { echo "fit_variant: MV_GAP not set: FAIL"; exit 1; }
${MAKE:-make} -s p2-offline RTLV1="$d/src" P2OFF_OBJDIR="$d/obj" NJOBS=4 > "$d/build.log" 2>&1 ||
  { tail -20 "$d/build.log"; echo "fit_variant: the build failed: FAIL"; exit 1; }
P2_VR_ROW=${VR_ROW:-10} bash tools/timing/tm_item.sh build/timing/emit/tm-all build/timing/streams/all.txt "$sel" "$log" \
  "$d/obj/p2-offline"
st=$?
rm -rf "$d/src" "$d/obj"
exit $st
