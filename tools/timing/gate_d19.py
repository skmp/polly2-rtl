#!/usr/bin/env python3
"""gate_d19.py: MT4's store checks on the D19 (c) probe (PLAN D19 "As decided"; docs/timing.md 17, 18): the RTL's
TM_D19 runs against the console's archived logs (dreamcast-tests fit/timemeas_logs runs 48, 50-54, 57-74), read by
dreamcast-tests' pvr-tests/timemeas/d19.py (its geometry, runs, line times and counters), so that both sides go through
the same code.

    tools/timing/gate_d19.py [--console <folder>] [--only gate] t=<rtl d19t log> o=<rtl d19o log>

<rtl ... log>: p2-offline's runs as the console's log (tools/timing/tm_log.py); a log given as a+b+...: read as one.

Gated (sort off, SPAN_SORT_CFG 0, the palette clock; lines 2 .. 30):
    ebottom   family 7 (part 3, ids 118-132: 12 columns 1 x h from line y0, W over the rest): each column set kept
              (re-used without a miss) exactly when the console's is (kept: the TA's single-tile bit clear, ISP word
              bit 21 = the tag's cache bypass, PLAN D20 (1); the TA sets it for a column that stays in one tile): d19.py table
              E's kept value (1 every column hits, 0 every one misses) on the same side of 0.5 (the value itself is
              reported: the RTL's hits are faster than the console's, run start, MT5: 1.26 against 1.16)
    kept16    family 2 (ids 26-35, 133-150: h full-height hot columns, W, k new one-pixel sprites a line): the re-use
              misses a line within 0.75 of the console's (the counter reads a line longer than its runs' bound as
              misses: the RTL's setups wait ~3.7 clk for every hit's run start on the shared ALU, MT5, +0.6 at h 8) (0 up to h + 1 = 16 kept primitives, every one from 17: the
              store's 16 kept entries; one-line primitives take none)
    hotcold   family 1 (ids 0-25: H anywhere on the line, k new ones, W): the re-use misses a line within 0.75 and the
              raster-earlier first-use runs H and W are shaded before (the overtaking) within 1.5 of the console's
    survival  family 3 (ids 36-53: M back after 7-55 setups): the re-use misses a line within 0.5
    extent    family 5 (ids 67-82: 1x2 / bbox + 1 / 1x16 / 1x4 columns): the re-use misses a line within 0.6
    ahead     the look-ahead (d19a, SPAN_SORT_CFG 0x101, the block 565 32x8 (b 0) and four 8x8 (b 1), bursts u 0-2):
              N - (DCalcCtrl 1 - 0) / 5 at N >= 16, the median over the cells, within 1.0 of the console's (table 23's
              11.2 and part 1's 10.3-11.3; the RTL's own block is about four times slower, its texture path MT6, so
              the single cells move by several sprites from one N to the next: the median, not the mean)
    pixels    family 4 (the order's pixels, PLAN D18 (a)): the stuck alpha (v 3 / 9: W's alpha 0 from line 18 sort off,
              24 sorted; refsw3 16 sort off) in every configuration against the console's; W's reader (line offset and
              setter place, d19.py table P) on every line, in every configuration, against the console's (K-OWN, PLAN
              D20 (1) "As decided": the readers' copy of the register at their set-ups, through the store; refsw3
              041577bb has the same lines)
    bypass    families 1, 2, 3, 5 with SPAN_SORT_CFG 0x10101 (the TSP cache bypassed): the first two re-used
              primitives' passed counts within 1.5 of the console's (0: no kept entry, so no hit overtakes a miss)
    sprite    D21 (a), (ii) the sprite table (d19s, part 1; d19.py table S): clocks a sprite (scene - twin + 1035) / sprites,
              untextured and 565, 1x1 / 1x4 / 4x4 / 2x8 / 4x8 / 1x8, SPAN_SORT_CFG 0x101 and 0x10101 within 1.0, sort off
              (every multi-line cell thrashes) within 5 %; the eight cheap-shadow cuts' cost a sprite (0x101, against
              1x1's) within 2.0
    dcalcs    D21 (a), (iii) the dcalcs bursts: DCalcCtrl 1's addition a sprite in the same cells, 0x101 and 0x10101, within
              1.0
    ahead block  D21 (a): the look-ahead cells with a block in use (d19a b 2: eight block primitives in use, b 3: the cut
              block, bursts u 0-3), 0x101 and 0x10101, the median over N >= 16 within 1.0
    D22       the cells of sprite / dcalcs / ahead block outside their tolerance after D21 (a) (PLAN D22, decided (a): reported, gated in MT5):
              printed "reported (D22: ...)", never FAIL; a D22 key back within its tolerance is printed as such
Reported: family 6 (the replacement's layouts: table F is a joint fit, d19.py), the look-ahead's other cells
(b 2 / b 3 / u 3 / u 4 / u 6, 0x10101, sort off), the families' re-use misses with SPAN_SORT_CFG 0x101 and 0x10101 (sorted,
the counter is not meaningful: the sorter shades a multi-line primitive in a few vertical visits, docs/timing.md 17.7),
the line clocks.

Ends with "setup-d19: <n> checks PASS, <m> FAIL, <r> reported"; exit 1 on a failure or when no gated check ran.
"""
import argparse
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DCT = os.environ.get("DCTESTS", os.path.join(os.path.dirname(ROOT), "dreamcast-tests"))
sys.path.insert(0, os.path.join(DCT, "pvr-tests", "timemeas"))
import d19  # noqa: E402

# the console's logs: part 1 (d19a, d19s), then part 2 sort off, part 3, 0x101 and 0x10101, read as one log
PART1 = "timemeas_run48_d19_part1.log"
PART2 = ["timemeas_run50_d19_part2_s0.log", "timemeas_run51_d19_part2_s1.log", "timemeas_run52_d19_part2_s2.log",
         "timemeas_run53_d19_part2_s3.log", "timemeas_run57_d19_part3.log", "timemeas_run54_d19_part2_s4_stopped.log"] + \
        [f"timemeas_run{58 + i}_d19_101_s{s}.log" for i, s in enumerate((16, 29, 42, 54, 67, 80, 93, 106))] + \
        [f"timemeas_run{66 + i}_d19_10101_s{s}.log" for i, s in enumerate((0, 13, 26, 39, 52, 65, 78, 91, 104))]

READERS = (0, 1, 5, 7, 8)          # family 4's reader variants (main.c TM_D19)

TOL = {"kept16": 0.75, "hotcold": 0.75, "survival": 0.5, "extent": 0.6}
TOL_PASSED = 1.5
TOL_AHEAD = 1.0
# D21 (a) (owner 2026-12-13): the sprite table (d19s, table S) and the dcalcs bursts. A cell: clocks a sprite (scene - twin +
# 1035) / sprites, DCalcCtrl 0; its DCalcCtrl 1 addition; 'cut': the eight cheap-shadow cuts' cost a sprite against 1x1's
TOL_CELL = 1.0          # clk a sprite, sorted (0x101, 0x10101)
TOL_CELL_OFF = 0.05     # sort off (every multi-line cell thrashes on both sides): relative
TOL_DCALC = 1.0         # DCalcCtrl 1's addition, clk a sprite
TOL_CUT = 2.0           # the cuts' cost (a difference of two cell differences), clk a sprite
S_MODES = {0: "0x101", 1: "0x10101", 2: "0 (off)", 3: "0x101 cuts"}
S_FMT = {0: "untextured", 2: "565"}
# D21 (a)'s leftovers outside the tolerances, put to the owner as PLAN D22 (status blocked): reported, never FAIL here, and
# listed by name in the gate's output (never silently). Keys: ("cell", f, wh, m), ("dcalc", f, wh, m), ("cut", f, wh),
# ("ahead", cfg, b, u). Filled from the D22 table (PLAN 5); a key outside it that misses its tolerance FAILs.
D22 = ({("cell", f, wh, m) for f in (0, 2) for wh in (404, 208, 408) for m in (0, 1, 2) if (f, wh, m) != (0, 208, 2) and
         (f, wh, m) != (2, 208, 2)} |
       {("dcalc", f, 208, m) for f in (0, 2) for m in (0, 1)} |
       {("cut", f, wh) for f in (0, 2) for wh in (108, 208, 404, 408)} |
       {("ahead", ci, b, u) for ci in (0, 1) for b in (2, 3) for u in range(4) if (b, u) != (2, 3)})
AH_CFG = {0: "0x101", 1: "0x10101", 2: "0 (off)"}     # d19a's configurations (main.c cfgs[])


def h_row(D, O, i):
    fam, a, kk, c = D[i]
    rs = d19.runs(d19.tags(d19.scene(fam, a, kk, c)))
    line, nf, nr, rm, passed, t, clk = d19.h_stats(rs, O[i]["rows"], d19.clocks(O[i]), i // 1000)
    # passed by the re-used primitives in the order sent (H and W first in family 1)
    pv = [sum(v) / len(v) for n, v in sorted(passed.items())]
    return line, rm, pv


def kept_e(D, O, i):
    fam, a, kk, c = D[i]
    y0, h = a // 100, a % 100
    rs = d19.runs(d19.tags(d19.scene(fam, a, kk, c)))
    t = d19.line_starts(rs, O[i]["rows"])
    lo, hi = max(1, y0 + 1), min(31, y0 + h - 1)
    line = (t[hi] - t[lo]) * d19.clocks(O[i]) / (hi - lo) / d19.MISS
    hit = (32 + d19.RUN * (kk + 1) + 24) / d19.MISS
    return (kk - line) / (kk - hit)


def ahead_cells(T, ci, cells):
    out = []
    for (b, u) in cells:
        for N in (16, 20, 24, 28, 32):
            v = [T.get(("d19a", ci, 10 * b + u, N, d)) for d in (0, 1)]
            if None in v:
                continue
            out.append(N - (v[1][2] - v[0][2]) / 2 / 64 / 5)
    return out


def sprite_cells(T):
    """table S's numbers (d19.py table_S): {(f, wh, m): (clk a sprite, DCalcCtrl 1's addition)}, {(f, wh): cut}"""
    cells, cut, base = {}, {}, {}
    for f in S_FMT:
        for wh in d19.SHAPES:
            n = 1024 // ((wh // 100) * (wh % 100))
            for m in S_MODES:
                v = [[T.get(("d19s", m, f, wh, 10 * d + c)) for c in (0, 1)] for d in (0, 1)]
                if any(x is None for r in v for x in r):
                    continue
                w = [(v[d][0][2] - v[d][1][2]) / 2 / n + 1035 / n for d in (0, 1)]
                cells[(f, wh, m)] = (w[0], w[1] - w[0])
                base[(f, wh, m)] = (v[0][0][2] - v[0][1][2]) / 2 / n
            if (f, wh, 0) in base and (f, wh, 3) in base:
                cut[(f, wh)] = base[(f, wh, 3)] - base[(f, wh, 0)]
        for wh in d19.SHAPES:
            if (f, wh) in cut and (f, 101) in cut and wh != 101:
                cut[(f, wh)] -= cut[(f, 101)]
        cut.pop((f, 101), None)
    return cells, cut


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--console", default=os.path.join(DCT, "fit", "timemeas_logs"))
    ap.add_argument("--only")
    ap.add_argument("runs", nargs="*")
    args = ap.parse_args()
    R = dict(x.split("=", 1) for x in args.runs)
    if "t" not in R or "o" not in R:
        sys.exit("gate_d19: wants t=<rtl d19t log> o=<rtl d19o log>")
    CT, _, _ = d19.load(os.path.join(args.console, PART1))
    _, CD, CO = d19.load("+".join(os.path.join(args.console, p) for p in PART2))
    RT, _, _ = d19.load(R["t"])
    _, RD, RO = d19.load(R["o"])
    npass = nfail = nrep = 0

    def chk(ok, msg):
        nonlocal npass, nfail
        if ok:
            npass += 1
        else:
            nfail += 1
        print(f"setup-d19 {msg}: {'PASS' if ok else 'FAIL'}")

    def rep(msg):
        nonlocal nrep
        nrep += 1
        print(f"setup-d19 {msg}: reported")

    both = sorted(i for i in CO if i in RO and i in CD)
    for i in (i for i in both if i < 1000 and CD[i][0] == 7):
        kc, kr = kept_e(CD, CO, i), kept_e(RD, RO, i)
        chk((kc > 0.5) == (kr > 0.5),
            f"ebottom {i:4d} {d19.fmt_scene(*CD[i]):22s}: kept console {kc:5.2f} rtl {kr:5.2f} (the same side of 0.5)")
    names = {2: "kept16", 1: "hotcold", 3: "survival", 5: "extent", 6: "replacement"}
    for i in (i for i in both if CD[i][0] in names):
        fam = CD[i][0]
        lc, mc, pc = h_row(CD, CO, i)
        lr, mr, pr = h_row(RD, RO, i)
        s = (f"{names[fam]} {i:4d} {d19.fmt_scene(*CD[i]):34s}: re-use misses a line console {mc:5.2f} rtl {mr:5.2f}; line "
             f"{lc:7.1f} / {lr:7.1f}")
        if i >= 2000 and fam != 6:
            # the TSP cache bypassed (SPAN_SORT_CFG bit 16): no kept entry, so no re-used primitive's hit overtakes a
            # miss; the passed counts (0 on the console) gate that bit 16 is honoured (mutant bypass-ignored)
            chk(len(pc) >= 2 and len(pr) >= 2 and all(abs(x - y) <= TOL_PASSED for x, y in zip(pc[:2], pr[:2])),
                f"{names[fam]} {i:4d} {d19.fmt_scene(*CD[i]):34s}: passed console "
                f"{' '.join(f'{x:4.1f}' for x in pc[:2])} rtl {' '.join(f'{x:4.1f}' for x in pr[:2])} (SPAN_SORT_CFG "
                f"0x10101, within {TOL_PASSED})")
        if i >= 1000 or fam == 6:
            rep(s + f"; passed {' '.join(f'{x:4.1f}' for x in pc[:2])} / {' '.join(f'{x:4.1f}' for x in pr[:2])}"
                + (" (SPAN_SORT_CFG " + d19.CFG_NAMES[i // 1000] + ")" if i >= 1000 else ""))
            continue
        ok = abs(mc - mr) <= TOL[names[fam]]
        if fam == 1:
            ok = ok and len(pc) >= 2 and len(pr) >= 2 and all(abs(x - y) <= TOL_PASSED for x, y in zip(pc[:2], pr[:2]))
            s += f"; H / W passed console {pc[0]:4.1f} / {pc[1]:4.1f} rtl {pr[0]:4.1f} / {pr[1]:4.1f} (within {TOL_PASSED})"
        chk(ok, s + f" (within {TOL[names[fam]]})")
    # the order's pixels (PLAN D18 (a): the order-dependent cells against the console's): family 4's readers, W(y) on
    # lines 2 .. 30 (d19.py table P, decoded), and the stuck alpha (v 3, 9: where W's alpha turns 0, H(17), W(16), the
    # zero lines). Gated: the stuck alpha and the readers in every configuration against the console (the readers:
    # K-OWN, PLAN D20 (1))
    for i in (i for i in both if CD[i][0] == 4):
        fam, a, kk, c = CD[i]
        if a in READERS:
            lc = [x[1] for x in d19.p_lines(CO, i, a, kk)]
            lr = [x[1] for x in d19.p_lines(RO, i, a, kk)]
            same = sum(1 for x, y in zip(lc, lr) if x == y)
            msg = (f"pixels {i:4d} {d19.fmt_scene(*CD[i]):12s} ({d19.CFG_NAMES[i // 1000]}): the reader's line offset:place "
                   f"equal to the console's on {same} of {len(lc)} lines; console {d19.hist(lc)}; rtl {d19.hist(lr)}")
            chk(same == len(lc) and len(lc) == len(lr) and len(lc) > 0, msg)
        elif a in (3, 9):
            def st(O):
                rows = O[i]["rows"]
                al = [(rows[y][31] >> 24) & 0xff for y in range(32)]
                return (next((y for y in range(32) if al[y] == 0), None), (rows[17][0] >> 24) & 0xff, al[16],
                        sum(1 for v in al if v == 0))
            sc, sr = st(CO), st(RO)
            chk(sc == sr, f"pixels {i:4d} {d19.fmt_scene(*CD[i]):12s} ({d19.CFG_NAMES[i // 1000]}): stuck alpha (W 0 from line, "
                f"H(17), W(16), zero lines) console {sc} rtl {sr}")
    gated = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)]
    ac, ar = ahead_cells(CT, 0, gated), ahead_cells(RT, 0, gated)
    if ac and ar:
        mc, mr = statistics.median(ac), statistics.median(ar)
        chk(abs(mc - mr) <= TOL_AHEAD, f"ahead 0x101 b 0-1 u 0-2, N >= 16: sprites set up ahead, the median of {len(ac)} / "
            f"{len(ar)} cells console {mc:5.2f} rtl {mr:5.2f} (within {TOL_AHEAD})")
    else:
        chk(False, "ahead: no d19a cells")
    # D21 (a): (ii) the sprite table, (iii) the dcalcs bursts (d19s, part 1 against the RTL's d19t), and the look-ahead cells
    # with a block in use (d19a b 2: eight block primitives in use, b 3: the cut block; 0x101 and 0x10101)
    def chk22(key, ok, msg):
        if key in D22:
            rep(msg + (" (D22 (a): outside the tolerance, reported, gated in MT5)" if not ok else " (D22's key, now within the tolerance)"))
        else:
            chk(ok, msg)
    sc, scut = sprite_cells(CT)
    sr, rcut = sprite_cells(RT)
    if not sc or not sr:
        chk(False, "sprite: no d19s cells")
    for key in sorted(k for k in sc if k in sr):
        f, wh, m = key
        (c0, cd), (r0, rd) = sc[key], sr[key]
        nm = f"{S_FMT[f]} {wh // 100}x{wh % 100} SPAN_SORT_CFG {S_MODES[m]}"
        if m == 3:
            continue
        if m == 2 and wh % 100 > 1:
            ok = abs(r0 - c0) <= TOL_CELL_OFF * c0
            chk22(("cell", f, wh, m), ok, f"sprite {nm}: clk a sprite console {c0:6.1f} rtl {r0:6.1f} (within {TOL_CELL_OFF:.0%})")
        else:
            ok = abs(r0 - c0) <= TOL_CELL
            chk22(("cell", f, wh, m), ok, f"sprite {nm}: clk a sprite console {c0:6.1f} rtl {r0:6.1f} (within {TOL_CELL})")
        if m in (0, 1):
            ok = abs(rd - cd) <= TOL_DCALC
            chk22(("dcalc", f, wh, m), ok, f"dcalcs {nm}: DCalcCtrl 1 adds console {cd:+5.2f} rtl {rd:+5.2f} a sprite "
                  f"(within {TOL_DCALC})")
        else:
            rep(f"dcalcs {nm}: DCalcCtrl 1 adds console {cd:+5.2f} rtl {rd:+5.2f} a sprite")
    for key in sorted(k for k in scut if k in rcut):
        f, wh = key
        ok = abs(rcut[key] - scut[key]) <= TOL_CUT
        chk22(("cut", f, wh), ok, f"sprite {S_FMT[f]} {wh // 100}x{wh % 100} the eight cheap-shadow cuts (0x101): "
              f"console {scut[key]:+6.1f} rtl {rcut[key]:+6.1f} a sprite (within {TOL_CUT})")
    for ci in (0, 1):
        for b in (2, 3):
            for u in (0, 1, 2, 3):
                c, r = ahead_cells(CT, ci, [(b, u)]), ahead_cells(RT, ci, [(b, u)])
                if not c or not r:
                    continue
                mc, mr = statistics.median(c), statistics.median(r)
                chk22(("ahead", ci, b, u), abs(mc - mr) <= TOL_AHEAD,
                      f"ahead block cfg {AH_CFG[ci]:7s} b {b} u {u}: sprites set up ahead, the median of {len(c)} / {len(r)} "
                      f"cells console {mc:6.2f} rtl {mr:6.2f} (within {TOL_AHEAD})")
    if args.only != "gate":
        for ci in (0, 1, 2):
            for b in range(4):
                for u in (0, 1, 2, 3, 4, 6):
                    c, r = ahead_cells(CT, ci, [(b, u)]), ahead_cells(RT, ci, [(b, u)])
                    if c and r:
                        rep(f"ahead cfg {AH_CFG[ci]:7s} b {b} u {u}: median console {statistics.median(c):6.2f} rtl "
                            f"{statistics.median(r):6.2f} (cells {' '.join(f'{x:5.1f}' for x in r)})")
    print(f"setup-d19: {npass} checks PASS, {nfail} FAIL, {nrep} reported")
    return 1 if nfail or not npass else 0


if __name__ == "__main__":
    sys.exit(main())
