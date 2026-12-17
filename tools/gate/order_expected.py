#!/usr/bin/env python3
"""order_expected.py: the pinned list of cells whose pixels differ from refsw3 only through the TSP's order (PLAN 5 D18
(a), MT4; docs/timing.md 16.7): tb/frames/order_expected.txt.

The store's overtaking (ARCHITECTURE 3.7.1 As built (MT4)) shades a SHADE pass's runs in another order than refsw3's sorter
order. A pass's runs are pixel-disjoint, so only the state the TSP carries from pixel to pixel can differ: tspAlphaStuck,
and what a later blend reads of such a pixel (K-OWN, PLAN D20 (1), refsw3 041577bb: the readers' offset colour is the
register's value at their set-ups, which refsw3 makes in the same queue order as the RTL, so it is not in this class). The testbenches count those differences in their own class (tsp-tile:
"tsp_tile: order (MT4, PLAN D18) in case <case>: <a> pixels shaded out of refsw3's order, <b> pixel differences, <c> pass
ends and <d> buffer / video memory words the order explains") instead of failing them; this list pins them, as
races_expected.py pins the VRAM-race renders (D13 (a)): a case that enters or leaves the list, or whose counts change,
fails the gate. Only the cases that ran are checked.

    tools/gate/order_expected.py --gate tsp-tile [--write] [--selftest] <item logs ...>

The list, one line a case with differences the order explains (b, c or d not 0), and one a frames render that differs
(frames_cmp.py prints a listed render in its own class, "order class (PLAN D18)", and the renders after it in its case):
    tsp-tile <case> <pixel differences> <pass ends> <words> <reason> | <console evidence>
    frames <case> <configuration> r<render> <words that differ> <reason> | <console evidence>
--write: the lines of the cases that ran replaced by what they gave (from an accepted run; the reason and evidence of a
line kept, a new line's "(reason)" to be filled in by hand; review the diff). --selftest: a changed count, a dropped line
and an extra line must fail (made on a copy). Ends with "order-expected: <gate>: ...: PASS" or FAIL; exit 1 on a difference.
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIST = os.path.join(ROOT, "tb", "frames", "order_expected.txt")
RE_ORD = re.compile(r"^tsp_tile: order \(MT4, PLAN D18\) in case (\S+): (\d+) pixels shaded out of refsw3's order, (\d+) pixel "
                    r"differences, (\d+) pass ends and (\d+) buffer")
RE_RAN = re.compile(r"^tsp_tile: case (\S+): \d+ renders")
RE_F_ORD = re.compile(r"^frames_cmp: (\S+) (\S+): r(\d+): order class \(PLAN D18\): (\d+) words differ")
RE_F_DIFF = re.compile(r"^frames_cmp: (\S+) (\S+): r(\d+): (\d+) words differ, the first")
RE_F_RAN = re.compile(r"^frames_cmp: (\S+) (\S+): (\d+) renders, ")


def observe(logs, gate="tsp-tile"):
    ran, seen = set(), {}
    for p in logs:
        try:
            lines = open(p, errors="replace").read().splitlines()
        except OSError:
            continue
        for l in lines:
            if gate == "frames":
                # a frames render: "<case> <cfg> r<k>" -> (words,); a listed one prints "order class", an unlisted one
                # differing for any reason prints "words differ, the first" (frames_cmp fails it anyway)
                m = RE_F_RAN.match(l)
                if m:
                    for k in range(int(m[3])):
                        ran.add(f"{m[1]} {m[2]} r{k}")
                m = RE_F_ORD.match(l) or RE_F_DIFF.match(l)
                if m:
                    seen[f"{m[1]} {m[2]} r{m[3]}"] = (m[4],)
                continue
            m = RE_RAN.match(l)
            if m:
                ran.add(m[1])
            m = RE_ORD.match(l)
            if m and (int(m[3]) or int(m[4]) or int(m[5])):
                seen[m[1]] = (m[3], m[4], m[5])
    return ran, seen


def read_list(gate, path):
    out, rest, other = {}, {}, []
    if os.path.exists(path):
        for l in open(path):
            w = l.split()
            if gate == "frames" and len(w) >= 5 and w[0] == gate:
                out[" ".join(w[1:4])] = (w[4],)
                rest[" ".join(w[1:4])] = " ".join(w[5:])
            elif gate != "frames" and len(w) >= 5 and w[0] == gate:
                out[w[1]] = tuple(w[2:5])
                rest[w[1]] = " ".join(w[5:])
            else:
                other.append(l.rstrip("\n"))
    return out, rest, other


def compare(listed, ran, seen):
    bad = []
    for k, v in sorted(seen.items()):
        if k not in listed:
            bad.append(f"enters the list: {k} {' '.join(v)}")
        elif listed[k] != v:
            bad.append(f"its counts change: {k} {' '.join(listed[k])} -> {' '.join(v)}")
    for k, v in sorted(listed.items()):
        if k in ran and k not in seen:
            bad.append(f"leaves the list: {k} {' '.join(v)} (no difference the order explains there now)")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", required=True, choices=["tsp-tile", "frames"])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("logs", nargs="*")
    a = ap.parse_args()
    ran, seen = observe(a.logs, a.gate)
    listed, rest, other = read_list(a.gate, LIST)
    if a.write:
        keep = {k: v for k, v in listed.items() if k not in ran}
        keep.update(seen)
        with open(LIST, "w") as f:
            for l in other:
                f.write(l + "\n")
            for k in sorted(keep):
                f.write(f"{a.gate} {k} {' '.join(keep[k])} {rest.get(k) or '(reason) | (console evidence)'}\n")
        print(f"order-expected: {a.gate}: wrote {len(keep)} lines")
        return 0
    if a.selftest:
        if seen:
            k = sorted(seen)[0]
            l2 = dict(listed)
            l2[k] = (str(int(seen[k][0]) + 1),) + seen[k][1:]
            l3 = {x: y for x, y in listed.items() if x != k}
            l4 = dict(listed)
            st_k = "__selftest__ base r0" if a.gate == "frames" else "build/pre/__selftest__"
            l4[st_k] = ("1",) if a.gate == "frames" else ("1", "0", "0")
            ran4 = ran | {st_k}
            ok = compare(l2, ran, seen) and compare(l3, ran, seen) and compare(l4, ran4, seen)
        else:
            st_k = "__selftest__ base r0" if a.gate == "frames" else "build/pre/__selftest__"
            l4 = {st_k: ("1",) if a.gate == "frames" else ("1", "0", "0")}
            ok = bool(compare(l4, ran | {st_k}, seen))
        print(f"order-expected: selftest {'PASS' if ok else 'FAIL'}")
        if not ok:
            return 1
    bad = compare(listed, ran, seen)
    for b in bad:
        print(f"order-expected: {a.gate}: {b}: FAIL")
    print(f"order-expected: {a.gate}: {len(seen)} cases with differences the order explains in {len(ran)} cases that ran, "
          f"{sum(1 for k in listed if k in ran)} lines listed for them: {'FAIL' if bad else 'PASS'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
