#!/usr/bin/env python3
"""gate_timing.py: the timing gate's checks (PLAN 1.5, MT0; conventions.md 7.6.2) on p2-offline's logs of the timemeas
emissions against the console's archived logs.

    tools/timing/gate_timing.py --spec <file> [--groups g,g] [--k K | --fit] [--console <folder>] <sim log> ...
    tools/timing/gate_timing.py --table <out> [--k K] [--console <folder>] <sim log> ...

The sim logs (tools/timing/tm_item.sh's) of any variants, merged per scene key: a key's RTL clocks are its timed renders'
least (tmlib.timed). The console's: the least over fit/timemeas_logs/timemeas_run*.log (analyze.py's), counts / 2.

The spec (tb/timing/gate.txt), one check a line, "|"-separated:
    <group> | fit   | <field> | <key>                       the K fit (--fit): K = round(console - rtl) - 7, the middle of
                                                           the poll's 0-14 (a reading is late by 0 to 14 clocks)
    <group> | abs   | <field> | <key>                       0 <= console - (rtl + K) <= 14
    <group> | diff  | <field> | <key A> - <key B>           |(console A - B) - (rtl A - B)| <= 5
    <group> | slope | <field> | <x> = <key A> - <key B> | <x> = ...   the least-squares slopes of (A - B) against x, console
                                                           and RTL, within 0.1 clk an object
    <group> | fitdiff | <field> | <key A> - <key B>         a difference a fit is made on (--fitdiff prints console, rtl
                                                           and the error; make timing-fit's VR_ROW sweep, MT1's MV_GAP)
    <group> | mdiff | <field> | <key A> - <key B> | ...     MT1: repeats of one difference (the same work in scenes
                                                           that differ in what the ISP does not see): |mean console -
                                                           mean rtl| <= 5
    <group> | runs | <field> | <runs a tile> <wo> | <key 32> | <key 64>
                                                           MT2: the runs still to shade when the ISP ends, analyze.py's
                                                           table 27 on both sides: lead = tsp - isp at 64 tiles, pace =
                                                           (tsp 64 - tsp 32) / 32, runs left = (lead - wo) / pace x runs a
                                                           tile (wo: the last tile's write-out analyze.py takes, 1357 at
                                                           0888, 1045 at 565); |console - rtl| <= RUNS runs (<field>:
                                                           tsp, unused). The lead and the pace are printed with it
    <group> | fitruns | ...                                 the same, a point of a fit (--fitruns: each point's console,
                                                           rtl, error and the sum of squares; make timing-fit T=ispq);
                                                           never gated (PLAN 0 rule 6), skipped by the stage gate
    <group> | rfitruns | ...                                a point of the planned fit that is reported: printed by
                                                           --fitruns with the sum over every point, not in the fitted
                                                           sum; reported as rruns in the stage gate
    <group> | rhidden | <field> | <what> <a> | <L> ...       MT2, reported: analyze.py's table 24 (spanpos / spanq: runs
                                                           hidden ahead of the shading, 30 L - extra / c, c the clocks a
                                                           run from L 4 .. 8)
    <group> | per   | <field> | <N> | <key A> - <key B>    MT4: a per-object cost from one N, (A - B) / N on both sides,
                                                           within 0.1 clk an object (the slope from 0 to N objects; any
                                                           constant both scenes share cancels: the twin, or another
                                                           class's scene of the same layout)
    <group> | fitper | <field> | <N> | <key A> - <key B>   MT4: a per-object cost a fit is made on (make timing-fit
                                                           T=setup, --fitper <line id>: console, rtl, error); never gated
    <group> | r<kind> | ...                                 reported, not gated (rabs, rdiff, rslope, rmdiff, rruns, rper): the
                                                           same numbers, "reported" instead of PASS / FAIL (PLAN 0 rule 6:
                                                           a mechanism still GAP)
A slope's point may also be a single key (<x> = <key>): its value itself (the slope of a scene against its object count).
<field>: tsp (the TSP's end-of-render bit) or isp (the ISP's). K: --k, else tb/timing/k.txt. A check whose keys the
console or the RTL lacks fails. Prints a line a check ("<group> <kind> ...: console <c> rtl <r> ...: PASS / FAIL"), then
"timing: <n> checks, <f> failures" and "timing: PASS" / "FAIL"; exit 1 on a failure. --fit prints "K <value>" (and the
fit scene's numbers) instead and checks nothing.

--table: every scene of the logs, console against RTL, to <out> (tab-separated: key, console tsp / isp, rtl tsp / isp,
the residual console - (rtl + K) of each, in clocks; "-" where one is missing), and a summary on stdout: how many scenes
fall in 0..14, below, above, per kind (the key's first word).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tmlib  # noqa: E402

POLL = 14       # clocks: a poll turn (140 ns)
DIFF = 5        # clocks: a single difference's repeatability
SLOPE = 0.1     # clocks an object
RUNS = 5.0      # runs: the runs left when the ISP ends (MT2, docs/timing.md 13.4: the fit's worst residual, 4.3, rounded up;
                # PLAN 1.5, decision D14, accepted by the owner 2026-12-08)


def runs_left(src, spec, F):
    """analyze.py table 27 from a "<runs> <wo> | <key 32> | <key 64>" spec: (lead, pace, runs left) or None"""
    nr, wo = [float(x) for x in spec[0].split()]
    k32, k64 = norm(spec[1]), norm(spec[2])
    if k32 not in src or k64 not in src:
        return None
    t32, t64, i64 = src[k32][F["tsp"]], src[k64][F["tsp"]], src[k64][F["isp"]]
    lead, pace = t64 - i64, (t64 - t32) / 32
    return lead, pace, (lead - wo) / pace * nr


def hidden(src, what, a, Ls):
    """analyze.py table 24: per L the runs hidden, 30 L - extra / c; extra = clocks a tile over no cut (both passes
    averaged), c = the clocks a run from L 4 .. 8; None if a scene is missing"""
    def T(L, ps):
        return src.get(norm(f"{what} {a} {L} {ps} 0"), (None, None))[1]
    ex = {}
    for L in sorted(set(Ls) | {4, 8}):
        v = [T(L, ps) for ps in (0, 1)] + [T(0, ps) for ps in (0, 1)]
        if any(x is None for x in v):
            return None
        ex[L] = (v[0] - v[2] + v[1] - v[3]) / 2 / 64
    c = (ex[8] - ex[4]) / 120
    return c, {L: 30 * L - ex[L] / c for L in Ls}


def rtl_table(logs):
    R = {}
    for p in logs:
        scenes, _ = tmlib.parse_sim_log(p)
        for s in scenes:
            tr = tmlib.timed(s["renders"])
            if s["kind"] != "T" or not tr:
                continue
            v = (min(r["isp"] for r in tr), min(r["tsp"] for r in tr))
            old = R.get(s["key"])
            R[s["key"]] = v if old is None else (min(old[0], v[0]), min(old[1], v[1]))
    return R


def norm(k):
    return " ".join(k.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec")
    ap.add_argument("--groups")
    ap.add_argument("--k", type=float)
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--fitdiff", action="store_true")
    ap.add_argument("--fitruns", action="store_true")
    ap.add_argument("--fitper", help="MT4: print the fitper line whose 4th field is this name (console, rtl, error)")
    ap.add_argument("--table")
    ap.add_argument("--console", default=os.path.join(os.path.dirname(tmlib.ROOT), "dreamcast-tests", "fit", "timemeas_logs"))
    ap.add_argument("logs", nargs="+")
    a = ap.parse_args()
    C = {k: (v[0] / 2, v[2] / 2) for k, v in tmlib.load_console(a.console).items()}
    R = rtl_table(a.logs)
    F = {"isp": 0, "tsp": 1}

    if a.table:
        K = a.k if a.k is not None else tmlib.read_k()
        by = {}
        with open(a.table, "w") as f:
            f.write("key\tconsole_tsp\tconsole_isp\trtl_tsp\trtl_isp\tres_tsp\tres_isp\n")
            for key in sorted(set(R) | set(C), key=lambda k: (k.split()[0], [int(x) for x in k.split()[1:]])):
                c, r = C.get(key), R.get(key)
                if r is None:
                    continue
                if c is None:
                    f.write(f"{key}\t-\t-\t{r[1]}\t{r[0]}\t-\t-\n")
                    by.setdefault(key.split()[0], [0, 0, 0, 0, []])[3] += 1
                    continue
                res = [c[1] - (r[1] + K), c[0] - (r[0] + K)]
                f.write(f"{key}\t{c[1]:g}\t{c[0]:g}\t{r[1]}\t{r[0]}\t{res[0]:g}\t{res[1]:g}\n")
                b = by.setdefault(key.split()[0], [0, 0, 0, 0, []])
                b[0 if res[0] < 0 else 1 if res[0] <= POLL else 2] += 1
                b[4].append(res[0])
        tot = [0, 0, 0, 0]
        print(f"table: K {K:g}; per kind: scenes with the TSP's residual console - (rtl + K) below 0 / in 0..{POLL} / above {POLL}"
              f" / no console; the median residual")
        for kind in sorted(by):
            b = by[kind]
            med = sorted(b[4])[len(b[4]) // 2] if b[4] else float("nan")
            print(f"  {kind:12s} {b[0]:5d} {b[1]:5d} {b[2]:5d} {b[3]:5d}   median {med:9.1f}")
            for i in range(4):
                tot[i] += b[i]
        print(f"table: {sum(tot)} scenes: {tot[0]} below 0, {tot[1]} in 0..{POLL}, {tot[2]} above, {tot[3]} without a console number")
        return 0

    lines = []
    for raw in open(a.spec):
        raw = raw.split("#")[0].strip()
        if raw:
            lines.append([x.strip() for x in raw.split("|")])
    groups = set(a.groups.split(",")) if a.groups else None
    if a.fitdiff:
        fl = [l for l in lines if l[1] == "fitdiff" and (groups is None or l[0] in groups)]
        if len(fl) != 1:
            sys.exit("gate_timing: --fitdiff wants exactly one fitdiff line")
        ka, kb = [norm(x) for x in fl[0][3].split(" - ")]
        f = F[fl[0][2]]
        if any(k not in C or k not in R for k in (ka, kb)):
            sys.exit(f"gate_timing: {fl[0][3]}: a number is missing")
        c, r = C[ka][f] - C[kb][f], R[ka][f] - R[kb][f]
        print(f"fitdiff {fl[0][3]}: console {c:g} rtl {r} error {r - c:g}")
        return 0
    if a.fitper:
        fl = [l for l in lines if l[1] == "fitper" and (groups is None or l[0] in groups) and l[3].split()[0] == a.fitper]
        if len(fl) != 1:
            sys.exit(f"gate_timing: --fitper {a.fitper}: wants exactly one fitper line named so")
        nm, n = fl[0][3].split()
        ka, kb = [norm(x) for x in fl[0][4].split(" - ")]
        f = F[fl[0][2]]
        if any(k not in C or k not in R for k in (ka, kb)):
            sys.exit(f"gate_timing: {fl[0][4]}: a number is missing")
        c, r = (C[ka][f] - C[kb][f]) / float(n), (R[ka][f] - R[kb][f]) / float(n)
        print(f"fitper {nm} {fl[0][4]} / {n}: console {c:.3f} rtl {r:.3f} error {r - c:+.3f}")
        return 0
    if a.fitruns:
        fl = [l for l in lines if l[1] in ("fitruns", "rfitruns") and (groups is None or l[0] in groups)]
        if not any(l[1] == "fitruns" for l in fl):
            sys.exit("gate_timing: --fitruns wants fitruns lines")
        sse = sse_all = 0.0
        for l in fl:
            c, r = runs_left(C, l[3:], F), runs_left(R, l[3:], F)
            if c is None or r is None:
                sys.exit(f"gate_timing: {' | '.join(l[3:])}: a number is missing")
            e2 = (r[2] - c[2]) ** 2
            sse_all += e2
            if l[1] == "fitruns":
                sse += e2
            print(f"{l[1]} {l[4]} / {l[5]}: console {c[2]:.1f} rtl {r[2]:.1f} error {r[2] - c[2]:+.1f} (lead {c[0]:g} / {r[0]:g}, "
                  f"pace {c[1]:.1f} / {r[1]:.1f})" + (" (reported: not in the fitted sum)" if l[1] == "rfitruns" else ""))
        # MT2 round 2: the sum with the reported points too (the PLAN row's four points), printed, never fitted on
        if sse_all != sse:
            print(f"rfitruns: with the reported points, sum of squares {sse_all:.2f}")
        print(f"fitruns: sum of squares {sse:.2f}")
        return 0
    if a.fit:
        fits = [l for l in lines if l[1] == "fit" and (groups is None or l[0] in groups)]
        if len(fits) != 1:
            sys.exit("gate_timing: --fit wants exactly one fit line")
        g, _, field, key = fits[0]
        key = norm(key)
        if key not in C or key not in R:
            sys.exit(f"gate_timing: the fit scene {key} has no {'console' if key not in C else 'RTL'} number")
        c, r = C[key][F[field]], R[key][F[field]]
        K = round(c - r) - POLL // 2
        print(f"fit: {key} {field}: console {c:g} clk (least of the archived runs), rtl {r} clk")
        print(f"fit: K = round({c:g} - {r}) - {POLL // 2} = {K} (the reading's lateness taken as the middle of 0..{POLL})")
        print(f"K {K}")
        return 0
    K = a.k if a.k is not None else tmlib.read_k()
    n = fails = 0

    def val(src, key, field):
        key = norm(key)
        return src.get(key, (None, None))[F[field]]

    def pair(src, spec, field):
        if " - " not in spec and " + " not in spec:
            return val(src, norm(spec), field)
        # MT4: a sum of keys with signs, "A - B" or "A - B - C + D" (a difference of two differences)
        import re as _re
        toks = _re.split(r" ([-+]) ", " + " + spec.strip())
        tot = 0
        for sg, k in zip(toks[1::2], toks[2::2]):
            v = val(src, norm(k), field)
            if v is None:
                return None
            tot += v if sg == "+" else -v
        return tot

    reported = 0

    for l in lines:
        g, kind, field = l[0], l[1], l[2]
        if groups is not None and g not in groups:
            continue
        if kind in ("fit", "fitdiff"):
            continue
        # a fit's points are not gated (PLAN 0 rule 6: a parameter fitted on a number does not gate that number; MT2 round 3
        # reverts round 2's gating of them); make timing-fit T=ispq prints them. An rfitruns point (planned, not fitted on)
        # is reported as an rruns row
        if kind in ("fitruns", "fitper"):
            if kind == "fitper":      # MT4: a fit's point, printed as reported (PLAN 0 rule 6: not gated)
                kind = "rper"
                l = l[:3] + [l[3].split()[1]] + l[4:]
            else:
                continue
        if kind == "rfitruns":
            kind = "rruns"
        rep = kind.startswith("r") and kind[1:] in ("abs", "diff", "slope", "mdiff", "runs", "hidden", "per")
        if rep:
            kind = kind[1:]
        else:
            n += 1
        ok, msg = False, ""
        if kind == "abs":
            key = norm(l[3])
            c, r = val(C, key, field), val(R, key, field)
            if c is None or r is None:
                msg = f"{key}: {'no console number' if c is None else 'no RTL number'}"
            else:
                res = c - (r + K)
                ok = 0 <= res <= POLL
                msg = f"{key}: console {c:g} rtl {r} + K {K:g}: residual {res:g} (0..{POLL})"
        elif kind == "diff":
            c, r = pair(C, l[3], field), pair(R, l[3], field)
            if c is None or r is None:
                msg = f"{l[3]}: a number is missing"
            else:
                ok = abs(c - r) <= DIFF
                msg = f"{l[3]}: console {c:g} rtl {r} (within {DIFF})"
        elif kind == "slope":
            pts = []
            for t in l[3:]:
                x, spec = t.split("=", 1)
                pts.append((float(x), pair(C, spec, field), pair(R, spec, field)))
            if any(p[1] is None or p[2] is None for p in pts) or len(pts) < 2:
                msg = "a number is missing"
            else:
                def slope(ys):
                    xs = [p[0] for p in pts]
                    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
                    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
                sc, sr = slope([p[1] for p in pts]), slope([p[2] for p in pts])
                ok = abs(sc - sr) <= SLOPE
                msg = (f"{l[3].split('=', 1)[1].strip()} ...: x {','.join(f'{p[0]:g}' for p in pts)}: console {sc:.3f} rtl "
                       f"{sr:.3f} clk an object (within {SLOPE})")
        elif kind == "per":
            n_obj = float(l[3])
            c, r = pair(C, l[4], field), pair(R, l[4], field)
            if c is None or r is None:
                msg = f"{l[4]}: a number is missing"
            else:
                c, r = c / n_obj, r / n_obj
                ok = abs(c - r) <= SLOPE
                msg = f"{l[4]} / {l[3]}: console {c:.3f} rtl {r:.3f} clk an object (within {SLOPE})"
        elif kind == "mdiff":
            cs = [pair(C, t, field) for t in l[3:]]
            rs = [pair(R, t, field) for t in l[3:]]
            if any(x is None for x in cs + rs) or not cs:
                msg = f"{l[3]} ...: a number is missing"
            else:
                mc, mr = sum(cs) / len(cs), sum(rs) / len(rs)
                ok = abs(mc - mr) <= DIFF
                msg = (f"{l[3]} ... ({len(cs)} repeats): console {' '.join(f'{x:g}' for x in cs)} (mean {mc:.2f}) rtl "
                       f"{' '.join(f'{x:g}' for x in rs)} (mean {mr:.2f}) (within {DIFF})")
        elif kind == "runs":
            c, r = runs_left(C, l[3:], F), runs_left(R, l[3:], F)
            if c is None or r is None:
                msg = f"{l[4]} / {l[5]}: a number is missing"
            else:
                ok = abs(c[2] - r[2]) <= RUNS
                msg = (f"{l[4]} / {l[5]}: runs left console {c[2]:.1f} rtl {r[2]:.1f} (within {RUNS:g}); lead {c[0]:g} / "
                       f"{r[0]:g} clk, pace {c[1]:.1f} / {r[1]:.1f} clk a tile")
        elif kind == "hidden":
            what, av = l[3].split()
            Ls = [int(x) for x in l[4].split()]
            c, r = hidden(C, what, av, Ls), hidden(R, what, av, Ls)
            if c is None or r is None:
                msg = f"{l[3]}: a number is missing"
            else:
                msg = (f"{l[3]}: runs hidden by L (console / rtl): " + ", ".join(f"L{L} {c[1][L]:.0f} / {r[1][L]:.0f}" for L in Ls)
                       + f"; clk a run {c[0]:.2f} / {r[0]:.2f}")
                ok = all(45 <= c[1][L] for L in Ls if L >= 4) and all(abs(c[1][L] - r[1][L]) <= 10 for L in Ls if L >= 4)
        else:
            msg = f"unknown check kind {kind}"
        if rep:
            reported += 1
            print(f"{g} {kind} {field} {msg}: reported ({'within' if ok else 'outside'} the tolerance)")
            continue
        if not ok:
            fails += 1
        print(f"{g} {kind} {field} {msg}: {'PASS' if ok else 'FAIL'}")
    print(f"timing: {n} checks, {fails} failures" + (f"; {reported} reported" if reported else ""))
    print(f"timing: {'PASS' if fails == 0 and n > 0 else 'FAIL'}")
    return 0 if fails == 0 and n > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
