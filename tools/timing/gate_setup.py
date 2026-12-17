#!/usr/bin/env python3
"""gate_setup.py: MT4's store checks (PLAN MT4, D17-D19; docs/timing.md 16): T6's palette clock scenes (timemeas
TM_SETUPK2, run 45 with SPAN_SORT_CFG 0, run 46 with 0x101), the RTL's against the console's archived logs, through
dreamcast-tests' pvr-tests/timemeas/t6.py (its tags, runs, run times and line clocks).

    tools/timing/gate_setup.py [--console <folder>] --pal <palette writes file> [--only gate] sort0=<rtl log> [sort101=<rtl log>]

<rtl log>: the variant's p2-offline run as the console's log (tools/timing/tm_log.py). With the sorter off a line's runs are
shaded in raster order, so the clock between two runs' first pixels is the second run's cost (t6.py). The console's clock a
write is its scene's counts / 2 / writes (t6.py); the RTL's is the palette writes' own period (the header of --pal,
tools/timing/tm_order_writes.py: one write every 12.2408 clk), not counts / writes, which counts the clocks before the
first write as well (+0.4 % on scene 7).

Gated (sort off, lines 2 .. 30):
    period    scenes 50-63 (q columns 1x32 and a sprite: q + 1 primitives a line): up to 16 a line the misses a line (a run
              after a line's first costing 30 clk or more; hits cost 4-14, misses ~49) within 0.5 of the console's (none); from
              17 a line every run a miss, the line's clocks a primitive in 44 .. 54 on both sides and within 0.1 (the store's 16 entries,
              all or nothing; the count of misses is not compared there: the console's overtaking hits shorten some deltas)
    remiss    the clocks a further column costs from 17 primitives a line on (the slope of the line's clocks over q 16 ..
              24, every run a miss): within 0.1 clk a primitive
    miss      scenes 7, 125-128 (a new primitive a pixel: every run a miss): clocks a primitive (a line / 32) within 0.1
    keep      scenes 110-112 (two tiles, two region array entries, the same 4 / 8 / 12 columns and a sprite): the second
              tile's first line costs less than a steady line plus two setups (96 clk; the console's +4 .. +15, twelve
              setups would be +580): the store's entries are kept across entries
    hotcold   scenes 70-83 (H at x 0, k new one-pixel sprites, W over the rest, k 1 .. 24; MT4 after D19 (c)): the misses
              a line at most k + 0.25 (H and W, full height, kept; the new ones one-line, transient), and how many of line
              y's new ones are shaded after H(y + 1) and W(y) within 1.0 of the console's (the overtaking: min(k, ~15))
Reported:
    hits      the period scenes' clocks a line at 16 primitives a line (all hits: the hit's cost, run start, MT5)
    sorted    every scene's render clocks with SPAN_SORT_CFG 0x101 (run 46) and the PT, pinning scenes
Ends with "setup-t6: <n> checks PASS, <m> FAIL, <r> reported"; exit 1 on a failure or when no gated check ran.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DCT = os.environ.get("DCTESTS", os.path.join(os.path.dirname(ROOT), "dreamcast-tests"))
sys.path.insert(0, os.path.join(DCT, "pvr-tests", "timemeas"))
import t6  # noqa: E402

MISS = 30.0     # clk: a run costing this much or more is a setup (a miss)
TOL_MISS = 0.5  # misses a line
SLOPE = 0.1     # clk a primitive
KEEP = 96.0     # clk: two setups
ALLMISS = (44.0, 54.0)  # clk a primitive of a line whose every run is a setup (48 + the run's own)
HC_MISS = 0.25  # hot / cold: misses a line above k (the new ones), H and W kept
HC_OT = 1.0     # hot / cold: new ones shaded after H(y + 1) / W(y), against the console's


def cpw_of(S, k, pal):
    return pal if pal else S[k]["counts"] / 2.0 / S[k]["writes"]


def line_clocks(S, k, pal, tile=0):
    r = S[k]["tiles"][tile]
    c = cpw_of(S, k, pal)
    return [(r[y + 1][0] - r[y][0]) * c for y in range(31)]


def misses_a_line(S, k, pal, tile=0):
    sc = S[k]
    rows = sc["tiles"][tile]
    c = cpw_of(S, k, pal)
    rs = [(p, y, x0, n, rows[y][x0]) for (p, y, x0, n) in t6.runs(k, tile)]
    n = 0
    for i in range(1, len(rs)):
        if rs[i][1] == rs[i - 1][1] and 2 <= rs[i][1] <= 30 and (rs[i][4] - rs[i - 1][4]) * c >= MISS:
            n += 1
    return n / 29.0


def overtaken(S, k, kk, tile=0):
    r = S[k]["tiles"][tile]
    oh = sum(sum(1 for x in range(1, kk + 1) if r[y][x] > r[y + 1][0]) for y in range(4, 31)) / 27
    ow = sum(sum(1 for x in range(1, kk + 1) if r[y][x] > r[y][kk + 1]) for y in range(4, 31)) / 27
    return oh, ow


def slope(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--console", default=os.path.join(DCT, "fit", "timemeas_logs"))
    ap.add_argument("--pal", required=True)
    ap.add_argument("--only")
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    head = open(a.pal).readline()
    m = re.search(r"round\(v x ([0-9.]+)\)", head)
    if not m:
        sys.exit(f"gate_setup: no write period in {a.pal}'s header")
    pal = float(m.group(1))
    R = dict(x.split("=", 1) for x in a.runs)
    if "sort0" not in R:
        sys.exit("gate_setup: wants sort0=<rtl log>")
    C0 = t6.load(os.path.join(a.console, "timemeas_run45_setupk2_sort0.log"))
    C1 = t6.load(os.path.join(a.console, "timemeas_run46_setupk2_sort101.log"))
    R0 = t6.load(R["sort0"])
    R1 = t6.load(R["sort101"]) if "sort101" in R else None
    npass = nfail = nrep = 0

    def chk(ok, msg):
        nonlocal npass, nfail
        if ok:
            npass += 1
        else:
            nfail += 1
        print(f"setup-t6 {msg}: {'PASS' if ok else 'FAIL'}")

    def rep(msg):
        nonlocal nrep
        nrep += 1
        print(f"setup-t6 {msg}: reported")

    for k in range(50, 64):
        if k not in C0 or k not in R0:
            chk(False, f"period scene {k}: missing")
            continue
        q = t6.PER[k - 50]
        if q < 16:
            c, r = misses_a_line(C0, k, None), misses_a_line(R0, k, pal)
            chk(abs(c - r) <= TOL_MISS, f"period q {q:2d} ({q + 1} a line): misses a line console {c:5.2f} rtl {r:5.2f} (within {TOL_MISS})")
        else:
            c = sum(line_clocks(C0, k, None)[2:30]) / 28 / (q + 1)
            r = sum(line_clocks(R0, k, pal)[2:30]) / 28 / (q + 1)
            chk(all(ALLMISS[0] <= x <= ALLMISS[1] for x in (c, r)) and abs(c - r) <= SLOPE, f"period q {q:2d} ({q + 1} a line): every "
                f"run a miss, clocks a primitive console {c:5.2f} rtl {r:5.2f} (both in {ALLMISS[0]:g} .. {ALLMISS[1]:g}, within {SLOPE})")
    # the re-miss: the line's clocks over q 16 .. 24 (17 .. 25 a line, every run a miss)
    ks = [k for k in range(50, 64) if t6.PER[k - 50] >= 16]
    xs = [t6.PER[k - 50] for k in ks]
    lc = lambda S, k, p: sum(line_clocks(S, k, p)[2:30]) / 28
    sc, sr = slope(xs, [lc(C0, k, None) for k in ks]), slope(xs, [lc(R0, k, pal) for k in ks])
    chk(abs(sc - sr) <= SLOPE, f"remiss: clocks a further missing column, q {xs[0]} .. {xs[-1]}: console {sc:.2f} rtl {sr:.2f} (within {SLOPE})")
    for k, nm in ((7, "sprites, decal"), (125, "sprites, modulate"), (126, "sprites, offset colour"), (127, "sprites, DCalcCtrl 1"),
                  (128, "quads")):
        c, r = lc(C0, k, None) / 32, lc(R0, k, pal) / 32
        chk(abs(c - r) <= SLOPE, f"miss scene {k} ({nm}): clocks a primitive console {c:.2f} rtl {r:.2f} (within {SLOPE})")
    for k in (110, 111, 112):
        out = []
        for S, p in ((C0, None), (R0, pal)):
            l0 = line_clocks(S, k, p, 1)
            out.append((l0[0], sum(l0[2:30]) / 28))
        chk(out[1][0] - out[1][1] < KEEP, f"keep scene {k}: the second tile's first line / a steady line: console {out[0][0]:.1f} / "
            f"{out[0][1]:.1f}, rtl {out[1][0]:.1f} / {out[1][1]:.1f} (rtl's first line less than the steady one + {KEEP:g})")
    # MT4 after D19 (c): hot / cold gated (the kept entries and the overtaking: H and W never miss, the new ones of line
    # y shaded after H(y + 1) and W(y) as on the console, min(k, ~15))
    for k in range(70, 84):
        kk = t6.HC[k - 70]
        mc, mr = misses_a_line(C0, k, None), misses_a_line(R0, k, pal)
        oc, orr = overtaken(C0, k, kk), overtaken(R0, k, kk)
        chk(mr <= kk + HC_MISS and all(abs(x - y) <= HC_OT for x, y in zip(oc, orr)),
            f"hotcold k {kk:2d}: misses a line console {mc:5.2f} rtl {mr:5.2f} (rtl at most k + {HC_MISS}: H and W never miss); new "
            f"ones shaded after H(y+1) / W(y): console {oc[0]:4.1f} / {oc[1]:4.1f} rtl {orr[0]:4.1f} / {orr[1]:4.1f} (within {HC_OT})")
    if a.only != "gate":
        for k in range(50, 64):
            q = t6.PER[k - 50]
            rep(f"hits q {q:2d}: clocks a line console {lc(C0, k, None):7.1f} rtl {lc(R0, k, pal):7.1f}")
        for k in sorted(C0):
            if k in R0:
                rep(f"render scene {k:3d} sort off: console {C0[k]['counts'] / 2:.0f} rtl {R0[k]['counts'] / 2:.0f} clk"
                    + (f"; 0x101: console {C1[k]['counts'] / 2:.0f} rtl {R1[k]['counts'] / 2:.0f}" if R1 and k in C1 and k in R1 else ""))
    print(f"setup-t6: {npass} checks PASS, {nfail} FAIL, {nrep} reported")
    return 1 if nfail or not npass else 0


if __name__ == "__main__":
    sys.exit(main())
