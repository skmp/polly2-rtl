#!/usr/bin/env python3
"""gate_order.py: MT3's checks (PLAN MT3, 1.5; docs/timing.md 14): the order in which the TSP shades a tile, read with the
palette clock (timemeas TM_ORDER), the RTL's against the console's archived logs, through dreamcast-tests'
pvr-tests/timemeas/order.py (its tags, runs_of, sort_runs and violations: the window model and the glitch rule).

    tools/timing/gate_order.py --spec tb/timing/order.txt [--console <folder>] [--only gate] <variant>=<rtl log> ...

<rtl log>: a variant's p2-offline run as the console's log (tools/timing/tm_log.py), e.g. order=build/.../order.log.

The spec (tb/timing/order.txt), one line a comparison, "|"-separated:
    <kind> | <variant> | <console log> [<console log> ...] | <scenes> | <cfg> | <what>
<kind>:
    gate     gated, per scene and tile and console log: (a) the RTL's runs out of order along the window model at 96 equal
             the console's "rest" (its out-of-order runs at 96 that are not glitch pixels, order.py's split); (b) the window
             fingerprint: at each other window of order.py --fit (92, 94, 95, 97, 98, 100) the RTL's count is within the
             console's glitch pixels (at 96) of the console's count (a stale pixel moves a count by at most one)
    early    reported: scenes whose console order has early drains (GAP T5, decision D15): the console's rest, the RTL's,
             and the drains the console shaded early (order.py --drains' rule)
    rep      reported: the same numbers as `gate`, printed, not judged (single console runs, SPAN_SORT_CFG overrides)
    off      reported: the sorter off (SPAN_SORT_CFG bit 0 = 0): the runs out of order along raster order (window 1), the
             console's against the RTL's
<scenes>: "all" or a list of scene numbers and ranges (3,5-7); a scene a console log does not hold is skipped for that log.
<cfg>: the SPAN_SORT_CFG the variant ran with (hex); with bit 8 (offset sort) the strips of scenes 39 / 40 (two triangles
a column) are one primitive a column, as the RTL's key (order.py's tags for them are the triangles: its sort-off model).
Every line also prints the palette clock's end of render (the O line's counts) on both sides, reported.
Ends with "order: <n> checks PASS, <m> FAIL, <r> reported" and exits 1 on a failing check, a missing log or scene, or when
no gated check ran.
"""
import argparse
import os
import sys


def load_order_py(dct):
    sys.path.insert(0, os.path.join(dct, "pvr-tests", "timemeas"))
    import order  # noqa: E402
    return order


def scenes_of(spec, have):
    if spec == "all":
        return sorted(have)
    out = []
    for part in spec.split(","):
        a, _, b = part.strip().partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def tagmap(O, k, t, cfg):
    tm = O.tags(k, t)
    if tm is not None and (cfg & 0x100) and k in (39, 40):
        tm = [[x for x in range(32)] for _ in range(32)]
    return tm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--console", default=None)
    ap.add_argument("--only", default=None, help="only the lines of this kind (the mutant probe: gate)")
    ap.add_argument("logs", nargs="+")
    a = ap.parse_args()
    dct = os.environ.get("DCTESTS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                                                    "dreamcast-tests")
    O = load_order_py(dct)
    cdir = a.console or os.path.join(dct, "fit", "timemeas_logs")
    rtl = {}
    for x in a.logs:
        v, _, p = x.partition("=")
        rtl[v] = O.load(p)[0]
    W = [92, 94, 95, 97, 98, 100]
    npass = nfail = nrep = 0
    cache = {}

    def con(name):
        if name not in cache:
            cache[name] = O.load(os.path.join(cdir, name))[0]
        return cache[name]

    for raw in open(a.spec):
        raw = raw.split("#")[0].strip()
        if not raw:
            continue
        f = [x.strip() for x in raw.split("|")]
        kind, var, clogs, sc, cfg, what = f[0], f[1], f[2].split(), f[3], int(f[4], 16), f[5]
        if a.only and kind != a.only:
            continue
        if var not in rtl:
            print(f"order: {kind} {var}: no RTL log given: FAIL")
            nfail += 1
            continue
        R = rtl[var]
        print(f"== {kind} {var} (SPAN_SORT_CFG 0x{cfg:x}): {what}")
        rk = {k for (_, k) in R}
        for cl in clogs:
            C = con(cl)
            ck = {k for (_, k) in C}
            want = scenes_of(sc, ck)
            tot_c, tot_r = [0, 0, 0], [0, 0]
            for k in want:
                if k not in ck:
                    continue
                key = ("order", k)
                if k not in rk:
                    print(f"order: {kind} {var} scene {k}: not in the RTL's log: FAIL")
                    nfail += 1
                    continue
                cc, rc = C[key]["counts"], R[key]["counts"]
                for t in sorted(C[key]["tiles"]):
                    tm = tagmap(O, k, t, cfg)
                    if tm is None:
                        continue
                    cg, rg = C[key]["tiles"][t], R[key]["tiles"].get(t)
                    if rg is None or any(r is None for r in rg) or any(r is None for r in cg):
                        print(f"order: {kind} {var} scene {k} tile {t}: a line missing ({cl}): FAIL")
                        nfail += 1
                        continue
                    runs = O.runs_of(tm)
                    tag = f"{var} scene {k:2d} tile {t} ({cl.replace('timemeas_', '').replace('.log', '')}, {len(runs)} runs)"
                    if kind == "off":
                        ob = O.violations(cg, O.sort_runs(runs, 1)[0])
                        rb = O.violations(rg, O.sort_runs(runs, 1)[0])
                        print(f"order: roff {tag}: out of raster order console {sum(ob)} (glitch {ob[1]}), rtl {sum(rb)}; "
                              f"end of render console {cc} rtl {rc} counts: reported")
                        nrep += 1
                        tot_c[0] += ob[0]
                        tot_c[1] += ob[1]
                        tot_r[0] += sum(rb)
                        continue
                    cbad, cgl = O.violations(cg, O.sort_runs(runs, 96)[0])
                    rbad, rgl = O.violations(rg, O.sort_runs(runs, 96)[0])
                    craw = [sum(O.violations(cg, O.sort_runs(runs, w)[0])) for w in W]
                    rraw = [sum(O.violations(rg, O.sort_runs(runs, w)[0])) for w in W]
                    tot_c[0] += cbad
                    tot_c[1] += cgl
                    tot_r[0] += rbad + rgl
                    fp = " ".join(f"{w}:{x}/{y}" for w, x, y in zip(W, craw, rraw))
                    if kind == "gate":
                        ok1 = rbad + rgl == cbad
                        ok2 = all(abs(x - y) <= cgl for x, y in zip(craw, rraw))
                        print(f"order: at96 {tag}: console {cbad + cgl} (glitch {cgl}, rest {cbad}), rtl {rbad + rgl}: "
                              f"{'PASS' if ok1 else 'FAIL'}")
                        print(f"order: windows {tag}: console/rtl {fp} (within {cgl}): {'PASS' if ok2 else 'FAIL'}")
                        npass += ok1 + ok2
                        nfail += (not ok1) + (not ok2)
                    else:
                        extra = ""
                        if kind == "early" and cbad:
                            _, drains = O.sort_runs(runs, 96)
                            lo = min(min(r) for r in cg)
                            prev, ev = -1, []
                            for i, (p, rs) in enumerate(drains):
                                ts = sorted(cg[y][x] - lo for (_, y, x, n) in rs)
                                ts = [v for v in ts if v > ts[len(ts) // 2] - 60] or ts
                                if ts[0] < prev - 1:
                                    ev.append(f"#{i} primitive {p} lines {rs[0][1]}-{rs[-1][1]} at {ts[0]}")
                                else:
                                    prev = max(prev, ts[-1])
                            extra = "; early drains: " + ", ".join(ev)
                        print(f"order: r{kind} {tag}: at 96 console {cbad + cgl} (glitch {cgl}, rest {cbad}), rtl "
                              f"{rbad + rgl}; windows console/rtl {fp}{extra}: reported")
                        nrep += 1
                print(f"order: rclock {var} scene {k:2d} ({cl.replace('timemeas_', '').replace('.log', '')}): end of "
                      f"render console {cc} rtl {rc} counts (the palette 8 bpp texel: MT6): reported")
                nrep += 1
            if kind == "off":
                print(f"order: total {kind} {var} {cl}: console {tot_c[0] + tot_c[1]} out of raster order (glitch "
                      f"{tot_c[1]}), rtl {tot_r[0]}")
            else:
                print(f"order: total {kind} {var} {cl}: at 96 console {tot_c[0] + tot_c[1]} (glitch {tot_c[1]}, rest "
                      f"{tot_c[0]}), rtl {tot_r[0]}")
    if npass == 0 and nfail == 0:
        print("order: no gated check ran: FAIL")
        nfail = 1
    print(f"order: {npass} checks PASS, {nfail} FAIL, {nrep} reported")
    return 1 if nfail else 0


if __name__ == "__main__":
    sys.exit(main())
