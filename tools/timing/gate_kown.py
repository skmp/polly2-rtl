#!/usr/bin/env python3
"""gate_kown.py: MT4's K-OWN check (PLAN D20 "As decided"; docs/timing.md 21): the offset colour a reader (a bump map
without the offset bit) is lit by, taken at its set-ups from the register the setters' set-ups write, through the TSP's
store (which runs are set-ups). The RTL's runs of the three probes that pinned it, TM_D19 (its palette clock families:
d19o, SPAN_SORT_CFG 0 / 0x101 / 0x10101), TM_D20 and TM_D20B, against the console's archived logs (dreamcast-tests
fit/timemeas_logs runs 48-75, 76-84, 85-100), every readback pixel ("R" lines), every configuration.

    tools/timing/gate_kown.py [--present-only] <family>=<rtl log>,<refsw3-offline log> ...      family: d19, d20, d20b

<rtl log>: p2-offline's run as the console's log (tools/timing/tm_log.py); <refsw3-offline log>: refsw3-offline (the
pinned refcore, 041577bb) on the same emission (build/timing/emit/tm-<family> <dir> | refsw3-offline -), which says
which pixels refsw3 itself has as the console has them. A console scene is compared with the RTL's scene of the same
"D" line, as dreamcast-tests' own comparisons do (one console log at a time, a repeated key: its first).

Per pixel of a console scene:
    the palette clock (refsw3-offline writes 0xff000000 there: the clock is the CPU's palette writes, timed): skipped;
    refsw3 equal to the console on 32 bits: the RTL's 32 bits gated equal to the console's;
    refsw3 equal on alpha only (TM_D19's RGB carries the clock): the RTL's alpha gated (the reader's channel);
    refsw3 differs on alpha too: reported (the stuck alpha's onset, PLAN D20 (2): D19 scenes 63 / 83, D20 scene 12
    lines 16-18; refsw3's sorter order, not K-OWN), with the RTL's value against both.
One check a console scene with a gated pixel: PASS when every gated pixel is equal. A console scene the RTL's log does
not have fails (every scene of the three emissions runs), or with --present-only (the mutant probe's subset of TM_D19,
tools/timing/timing_probe.sh) is skipped.
Ends with "setup-kown: <n> checks PASS, <m> FAIL, <r> reported"; exit 1 on a failure or when no check ran.
"""
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DCT = os.environ.get("DCTESTS", os.path.join(os.path.dirname(ROOT), "dreamcast-tests"))
LOGS = os.path.join(DCT, "fit", "timemeas_logs")
CONSOLE = {"d19": "timemeas_run*_d19_*.log", "d20": "timemeas_run*_d20_*.log", "d20b": "timemeas_run*_d20b_*.log"}
CLOCK = 0xff000000


def parse(fn):
    """{scene key (its D line): {(R field 1, R field 2): [pixels]}}, a repeated key: its first clocked one"""
    scenes, cur = {}, None
    for ln in open(fn, errors="replace"):
        p = ln.split()
        if not p:
            continue
        if p[0] == "D":
            cur = " ".join(p)
            if cur in scenes:
                cur = None
            else:
                scenes[cur] = {}
        elif p[0] == "#" and cur is not None and not scenes[cur] and ("no render" in ln or "did not end" in ln):
            # tm_log.py: the scene was not clocked in this log (a split run's skipped render): its pixels are not its
            del scenes[cur]
            cur = None
        elif p[0] == "R" and cur is not None and len(p) >= 4:
            scenes[cur][(p[1], p[2])] = [int(t, 16) for t in p[3:]]
    return scenes


def run_no(fn):
    b = os.path.basename(fn)
    try:
        return int(b.split("_")[1][3:])
    except (IndexError, ValueError):
        return 1 << 30


def main():
    fams = []
    present = "--present-only" in sys.argv
    for a in (x for x in sys.argv[1:] if x != "--present-only"):
        k, _, v = a.partition("=")
        if k not in CONSOLE or "," not in v:
            print(__doc__)
            return 2
        rtl, ref = v.split(",", 1)
        fams.append((k, rtl, ref))
    if not fams:
        print(__doc__)
        return 2
    npass = nfail = nrep = 0
    for fam, rtl_fn, ref_fn in fams:
        rtl, ref = parse(rtl_fn), parse(ref_fn)
        files = sorted(glob.glob(os.path.join(LOGS, CONSOLE[fam])), key=run_no)
        if not files:
            print(f"setup-kown {fam}: no console log {CONSOLE[fam]} in {LOGS}: FAIL")
            nfail += 1
            continue
        fp = ff = fr = 0
        g32 = ga = 0
        for fn in files:
            hw = parse(fn)
            for key, rows in hw.items():
                if not rows:
                    continue
                where = f"{fam} {os.path.basename(fn)} [{key}]"
                if present and key not in rtl:
                    continue
                if key not in rtl or key not in ref:
                    print(f"setup-kown {where}: the scene is not in the "
                          f"{'RTL' if key not in rtl else 'refsw3-offline'} log: FAIL")
                    nfail += 1
                    ff += 1
                    continue
                r_rows, f_rows = rtl[key], ref[key]
                gated = bad = 0
                bads, reps = [], []
                for rk, hrow in rows.items():
                    rrow, frow = r_rows.get(rk, []), f_rows.get(rk, [])
                    for i, hv in enumerate(hrow):
                        fv = frow[i] if i < len(frow) else None
                        rv = rrow[i] if i < len(rrow) else None
                        if fv == CLOCK:
                            continue
                        if fv == hv:
                            gated += 1
                            g32 += 1
                            if rv != hv:
                                bad += 1
                                bads.append(f"R {rk[0]} {rk[1]} px {i}: rtl {rv if rv is None else format(rv, '08x')} "
                                            f"console {hv:08x}")
                        elif fv is not None and (fv >> 24) == (hv >> 24):
                            gated += 1
                            ga += 1
                            if rv is None or (rv >> 24) != (hv >> 24):
                                bad += 1
                                bads.append(f"R {rk[0]} {rk[1]} px {i}: rtl alpha "
                                            f"{'-' if rv is None else format(rv >> 24, '02x')} console {hv >> 24:02x}")
                        else:
                            reps.append(f"R {rk[0]} {rk[1]} px {i}: console {hv:08x} refsw3 "
                                        f"{'-' if fv is None else format(fv, '08x')} rtl {'-' if rv is None else format(rv, '08x')}"
                                        f"{'' if rv is None or fv is None else (' (rtl = console)' if rv >> 24 == hv >> 24 else ' (rtl = refsw3)' if rv >> 24 == fv >> 24 else '')}")
                if reps:
                    nrep += 1
                    fr += 1
                    rc = sum(1 for x in reps if x.endswith("(rtl = console)"))
                    print(f"setup-kown {where}: {len(reps)} pixels where refsw3 041577bb's alpha is not the console's, the "
                          f"RTL's equal to the console's on {rc}: reported (PLAN D20 (2), the stuck alpha's onset)")
                    for s in reps[:6]:
                        print(f"    {s}")
                if gated == 0:
                    continue
                if bad:
                    nfail += 1
                    ff += 1
                    print(f"setup-kown {where}: {bad} of {gated} gated pixels differ from the console: FAIL")
                    for s in bads[:8]:
                        print(f"    {s}")
                else:
                    npass += 1
                    fp += 1
        print(f"setup-kown {fam}: {fp} scenes PASS, {ff} FAIL, {fr} reported; pixels gated: {g32} on 32 bits, {ga} on alpha")
    print(f"setup-kown: {npass} checks PASS, {nfail} FAIL, {nrep} reported")
    return 1 if nfail or npass == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
