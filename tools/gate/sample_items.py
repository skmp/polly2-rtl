#!/usr/bin/env python3
"""sample_items.py: a seeded SAMPLE of a full gate's work items (the owner's rule from M9 on: exhaustive gates run as
samples each milestone and in full only once, after the last milestone; PLAN 0 rule 10).

    tools/gate/sample_items.py --seed S --gate <gate> --budget <wall s> [--jobs J] [--cost <file>]
                               [--always tools/gate/always_run.txt] [--whole <group,...>] [--every <group,...>]
                               [--prefix <group>:<renders>] [--case-key render|stream] [--scale [<group>:]X ...]
                               [--reduce <group>:tb|frames ...] [--also <quick gate's cost file> ...] <items in> <items out>
    tools/gate/sample_items.py --coverage <pq_results.tsv> [--cost <file>] [--calib-out <cost file>] [--scale ...]
                               <items in> <items out>

The input is the full gate's items file (tools/gate/pq.py's format, as gate_isp_tile.sh / gate_sort.sh write it); the
output keeps:
  1. every item of the --whole groups (a group exercising the milestone's own modules);
  2. every item the always-run file names (a line "<gate> <group> <id regex>": anything that ever failed stays in every
     sample); a line of this gate that names no item is an error (exit 1: the sample would silently lose it);
  3. every case FAMILY at least once for the --every groups (--unit family, the default since MT1: the owner's budget
     rule, "every case family touched"; --unit case: every case, as before): a family's item drawn at random from the
     items of its cases predicted at no more than twice the family's cheapest (or 120 s), and at most half the budget
     (0.25 with a --reduce kind; else its cheapest); MT2: a family whose cheapest item is predicted over 0.25 x the
     budget is covered by a reduced item (--reduce, below), or without a reducer taken whole up to the budget and past it
     listed and left to the exhaustive run; its items in the other groups are not drawn at random (MT1: frames-full's
     frames-vary scalermeas, predicted from a static estimate, ran into the item timeout). A case: the item's id
     without its /r<A>-<B> render range, --case-key render; or a stream's case with its SPAN_SORT_CFG group merged,
     --case-key stream: one of the configurations. A family (family_of): the case's name without build/pre/, the
     variant after '@', a scenegen seed's number (gen_<n>: one family), and then a dump's game (dump_<game>_<scene>:
     dump_<game>) or a test's stem (its first word before '_', trailing digits dropped: depthgaps_bglow2 -> depthgaps,
     bgneg2 -> bgneg). Where a group's items are whole cases (phase-halt), every item of
     the group is kept, in full. --prefix <group>:<R> (isp-tile-full's SAMPLE_PH_RENDERS only,
     not a default: an open decision of the owner's, PLAN D12)
     would cut the group's cases longer than R renders to their first R renders (`--renders 0-<R-1>`);
  3b. MT2 round 2 (the verifier): a mandatory item (always-run or a family's) predicted over REDUCE_CAP x the budget is
     cut where its group has a --reduce kind (never dropped: frames-hw-full's always-run test-vary depthgaps_zadd, 4,518 s,
     had fallen out of the gate and failed its sample step); while the mandatory items alone are predicted over MAND_SHARE
     (0.7) of the budget's CPU seconds the dearest reducible ones are cut to one common cap (the largest that fits); and
     every group the steps above left empty gets one item at random among its cheaper ones ("group": frames-hw-full's
     set-vary, png-vary and vout-vary had run none);
  4. then items drawn at random (seeded) from the rest while the predicted wall stays within the budget (predicted CPU
     seconds within budget x J x 0.85; an item predicted over 0.8 x the budget alone is never drawn: it would set the
     wall, left to the exhaustive run). These are the OPTIONAL items, listed in <items out>.optional
     ("<group>\t<id>"): tools/gate/pq.py --optional ... --deadline <budget> starts one only while its predicted end is
     within the budget, so a slow machine (this box runs from 1x to 3x, load and power) drops some instead of
     overrunning; the coverage of what ran is the --coverage line.
An item's predicted seconds (MT2, class Model; the owner: calibrate per group / family from measured per-item cost, MT1's
one global "#calib" factor swung 1.55 -> 3.33 -> 0.62 on frames-full, 0.33 -> 0.19 -> 0.37 on isp-tile-full): per group,
every measurement of the item (the cost file, whose fifth column numbers the run that measured it, and the file's history
<cost>.hist, every sampled run's measurements, appended by --coverage --calib-out), each run's speed fitted from the items
measured in more than one run (the reference: the linked runs' median speed, MT2 round 2); an item never measured: its static estimate times
its family's median measured / estimate in the group (3 or more measured), else its group's, else --scale (per group
with <group>:X, else all; the static calibration below). The estimates are written into <items out> (the queue's order
and the deadline use them); tools/gate/pq.py corrects the deadline's predictions per group as the run goes.
--reduce <group>:<kind> (MT2: "a family too heavy for the budget is split by render range or covered by a reduced item,
never silently dropped"): in the --every groups a family whose cheapest item is predicted over REDUCE_CAP (0.25) x the
budget is covered by that item cut to its first R renders (R = its renders x the cap / its predicted cost): kind tb, a
tile testbench's --renders 0-<R-1> (as --prefix); kind frames, tools/gate/frames_run.sh's FRAMES_RENDERS=<R>; a prefix
runs exactly the full item's first renders. Its line says what is left out (the later renders, the family's other items);
kind hw (MT2 round 2), a frames-hw test: tools/gate/frames_hw_run.sh's FRAMES_HW_CUT=<R>, its stream cut after its R-th
check point (a page dump or a readback; checks_of), the ids <id>/c0-<R-1>;
a family with no --reduce kind is taken whole up to the budget, past it listed and left to the exhaustive run. An item
never measured is drawn at random only while predicted at 0.1 x the budget or less. "sample: left out"
lines: per group the items and weight not drawn and the families not touched.
Static calibration (measured wall / static estimate, every cost file of agents/gates, m8, m9, verify-m9): phase-halt 0.07 ..
0.48, free-running 0.35 .. 1.81 (2026-11-23's clean-tree runs: phase-halt 0.21 and 0.22 in full, free-running 0.90);
the gates pass phase-halt:0.25 and free-running:1.0 to isp-tile-full, subset 0.35 and random 9 to sort-full.
The mandatory items (1-3) are never dropped; where they alone are predicted over the budget, a "sample: WARNING" line
says so. The choice depends only on the seed, the items and the cost file, never on what ran. Prints "sample: ..."
lines: the seed, the items and the weight kept (all and per group, %), the always-run items, the predicted wall.
--coverage: the same per-group lines for the items that ran (pq_results.tsv's PASS / FAIL), the optional items the
deadline dropped counted.
"""
import argparse
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pqlib  # noqa: E402


def case_of(iid, key):
    c = re.sub(r"/[rc]\d+-\d+$", "", iid)     # a render range (r) or a frames-hw cut (c, MT2 round 2)
    if key == "stream":
        c = re.sub(r"\.r\d+-\d+\.rs\.gz$", "", os.path.basename(c))
    return c


def family_of(case):
    """a case's family (the header's item 3)"""
    n = case.split("@", 1)[0]
    n = n[len("build/pre/"):] if n.startswith("build/pre/") else n
    n = n.rstrip("/").split("/")[-1] if "/" in n and not n.startswith("gen") else n
    if re.match(r"^gen_\d+", n):
        return "gen"
    w = n.split("_")
    if w[0] == "dump" and len(w) > 1:
        return "dump_" + w[1]
    f = re.sub(r"\d+$", "", w[0])
    return f or n


REDUCE_CAP = 0.25     # a reduced item's predicted wall, of the budget (MT2)
MAND_SHARE = 0.7      # the mandatory items' share of the budget's CPU seconds before the dearest are cut (MT2 round 2)
OVERDRAW = 3.0        # the optional pool, of the budget's CPU seconds (MT2 round 3: measured / predicted ran 0.35 .. 2.4)
FIXED = {}            # (group, id) -> predicted seconds of a reduced item from a measured prefix (reduce_item)


def item_case(it):
    """the capture folder an item runs (its renders are r0, r1, ...): a tile testbench's case from its @list and --shard,
    a frame item's from frames_run.sh's first argument"""
    m = re.search(r"@(\S+)", it[6])
    ci = re.search(r"--shard (\d+)/(\d+)", it[6])
    if m and ci:
        cases = [l.strip() for l in open(m.group(1)) if l.strip() and not l.startswith("#")]
        return cases[int(ci.group(1))]
    m = re.search(r"frames_run\.sh (\S+)", it[6])
    return m.group(1) if m else None


HWSTREAM = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "build", "hwstream")


def checks_of(it):
    """MT2 round 2: a frames-hw test item's check points (tools/gate/frames_hw_run.sh FRAMES_HW_CUT): the page dumps and
    the readbacks of its stream (build/hwstream/<run>/stream.txt), in stream order; 0 for another kind"""
    m = re.search(r"frames_hw_run\.sh test:(\S+)", it[6])
    if not m:
        return 0
    cap = os.path.join(os.environ.get("CAP_HW", HWSTREAM), m.group(1))
    n = 0
    try:
        for line in open(os.path.join(cap, "stream.txt")):
            if line.startswith("dump32 ") and re.search(r"/(page\d+\.off\.raw|readback\.bin)$", line.rstrip()):
                n += 1
    except OSError:
        return 0
    return n


def reduce_item(it, kind, cost, cap, model=None):
    """MT2: the item cut to its first R renders, R = its renders x cap / its predicted cost (at least 1), or, where an
    earlier run measured one of its prefixes (<id>/r0-<k>), R = cap / that prefix's cost a render (a case's renders do not
    cost alike: isp-tile-full's first 12 of ispcache's 18 cost 2950 s where 12 / 18 of the whole predicted 935); kind "tb"
    (a tile testbench: --renders 0-<R-1>, as --prefix) or "frames" (tools/gate/frames_run.sh: FRAMES_RENDERS=<R>); (item, R,
    n, its predicted seconds), or None (no kind for its group, no case found, or a single render)"""
    if not kind:
        return None
    if kind == "hw":
        n, unit = checks_of(it), "c"
    else:
        c = item_case(it)
        n, unit = (renders_of(c) if c else 0), "r"
    if n < 2:
        return None
    R = max(1, min(n - 1, int(n * cap / cost)))
    per = None
    if model is not None:
        pre = it[1] + f"/{unit}0-"
        meas = sorted((int(iid[len(pre):]) + 1, w) for (g, iid), w in model.b.items()
                      if g == it[0] and iid.startswith(pre) and iid[len(pre):].isdigit())
        if meas:
            # a measured prefix within the cap is reused whole (the longest such); else the shortest one, cut in
            # proportion. Never extended past a measured prefix: a case's later renders may cost far more (frames-full's
            # ispcache: its first 7 renders measured 59 s a render, its first 17 took over 3,600 s)
            fit = [(k, w) for k, w in meas if w <= cap]
            k, w = fit[-1] if fit else meas[0]
            R = max(1, min(n - 1, k if fit else int(k * cap / w)))
            per = w / k
    o = list(it)
    o[1] = f"{it[1]}/{unit}0-{R - 1}"
    o[2] = f"{float(it[2]) * R / n:.2f}"
    o[5] = re.sub(r"\.(txt|log)$", f".{unit}0-{R - 1}.\\1", it[5])
    if kind == "tb" and " --shard " in it[6] and "--renders" not in it[6]:
        o[6] = it[6].replace(" --shard ", f" --renders 0-{R - 1} --shard ", 1)
    elif kind == "frames" and "frames_run.sh" in it[6]:
        o[6] = f"FRAMES_RENDERS={R} " + it[6]
    elif kind == "hw" and "frames_hw_run.sh" in it[6]:
        # the stream cut after its R-th check point (a page dump or a readback): the pages and readbacks before it are
        # exactly the full run's (MT2 round 2, the verifier: "a test's stream could be cut at a page boundary")
        o[6] = f"FRAMES_HW_CUT={R} " + it[6]
    else:
        return None
    # its prediction: the measured prefix's seconds a render x R, else the whole item's prediction x R / n; predictor()
    # takes it as it is (not a static estimate)
    FIXED[(o[0], o[1])] = per * R if per else cost * R / n
    o[2] = f"{FIXED[(o[0], o[1])]:.2f}"
    return o, R, n


def renders_of(case):
    n = 0
    while os.path.isdir(os.path.join(case, f"r{n}")):
        n += 1
    return n


def read_items(path):
    items = []
    for line in open(path):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 7:
            items.append(f)
    return items


def scales(specs):
    """--scale [<group>:]X ...: {group or "": X}"""
    sc = {"": 1.0}
    for p in specs:
        g, _, x = p.rpartition(":")
        sc[g] = float(x)
    return sc


CALIB = ("#calib", "-")


class Model:
    """MT2's predictor (the owner: "calibrate per group / family from measured per-item cost"; MT1's one global factor
    swung 1.5 -> 3.3 -> 0.6 between runs). Every measurement of an item there is: the gate's cost file (each entry with
    the run that measured it), its history (<cost>.hist: every sampled run's measured items, appended by --coverage) and
    any --also cost file (items of the same command only). Per group, log wall = b(item) + s(run): s a run's speed (its
    load, its J, its machine), b an item's own cost; fitted by alternating medians within each set of runs linked by
    items measured in more than one of them, the reference of a set its runs' median speed (median s = 0: MT2 round 2;
    the gate's latest run as the anchor made one slow run move every prediction). An item measured anywhere: exp(b); one never measured: its static estimate times the median exp(b) /
    estimate of its family's measured items in the group (3 or more), else of its group's, else --scale. No global
    factor: a run on a busier box moves only its own s."""

    def __init__(self, sources, ref=None):
        # sources: [(tag, {(group, id): wall})]; ref: unused since MT2 round 2 (the median run is the reference)
        import math
        self.b, self.speed = {}, {}
        groups = {}
        for tag, d in sources:
            for (g, i), w in d.items():
                if w > 0 and g != CALIB[0]:
                    groups.setdefault(g, []).append((tag, i, math.log(w)))
        for g, ms in groups.items():
            by_item, by_run = {}, {}
            for t, i, lw in ms:
                by_item.setdefault(i, []).append((t, lw))
                by_run.setdefault(t, []).append((i, lw))
            # the runs' sets: union-find over the items measured in more than one run
            par = {t: t for t in by_run}

            def root(t):
                while par[t] != t:
                    par[t] = par[par[t]]
                    t = par[t]
                return t
            for v in by_item.values():
                ts = sorted({t for t, _ in v})
                for t in ts[1:]:
                    par[root(t)] = root(ts[0])
            comp = {}
            for t in by_run:
                comp.setdefault(root(t), []).append(t)
            s = {t: 0.0 for t in by_run}
            b = {}
            for _ in range(15):
                for i, v in by_item.items():
                    b[i] = med([lw - s[t] for t, lw in v])
                for t, v in by_run.items():
                    if len(comp[root(t)]) > 1:
                        s[t] = med([lw - b[i] for i, lw in v])
                # the reference of a set of linked runs: their MEDIAN speed (MT2 round 2, the verifier: anchored to the
                # gate's latest run, one run 2.2 x slower than the others doubled every prediction of isp-tile-full's
                # next sample; the measured / predicted ratios then swung 0.49 .. 1.82 between two seeds)
                for r, ts in comp.items():
                    sa = med([s[t] for t in ts])
                    for t in ts:
                        s[t] -= sa
            for i, v in by_item.items():
                self.b[(g, i)] = math.exp(med([lw - s[t] for t, lw in v]))
            self.speed[g] = {t: math.exp(x) for t, x in s.items()}

    def measured(self, g, i):
        return self.b.get((g, i))


def pqlib_stamp(tag):
    """a source tag's run number ("gate:3" -> 3)"""
    try:
        return int(tag.rsplit(":", 1)[1])
    except (ValueError, IndexError):
        return 0


def med(xs):
    xs = sorted(xs)
    n = len(xs)
    return 0.0 if not n else xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])


def read_hist(path):
    """<cost>.hist (MT2): lines "<group> <id> <wall> <cpu> <run>" (tab-separated), every item each sampled run measured,
    the run numbered as the cost file's fifth column -> [(run, {(g, id): wall})]"""
    runs = {}
    try:
        for line in open(path):
            f = line.rstrip("\n").split("\t")
            if len(f) >= 5:
                try:
                    runs.setdefault(f[4], {})[(f[0], f[1])] = float(f[2])
                except ValueError:
                    pass
    except OSError:
        pass
    return list(runs.items())


def gather(cost_path, also):
    """the measurements for Model: the cost file's entries by their run (tag "<file>:<run>"), its history, the --also
    files (their entries by their run); and the reference tag (the cost file's latest run)"""
    srcs = {}
    top = None
    if cost_path:
        st, mx = pqlib.read_cost_stamps(cost_path)
        c = pqlib.read_cost(cost_path)
        c.pop(CALIB, None)
        for k, w in c.items():
            srcs.setdefault(f"gate:{st.get(k, 0)}", {})[k] = w
        top = f"gate:{mx}"
        # the history's runs are the cost file's (the same run numbers): it keeps what a later run overwrote there
        for tag, d in read_hist(cost_path + ".hist"):
            for k, w in d.items():
                srcs.setdefault(f"gate:{tag}", {}).setdefault(k, w)
    return list(srcs.items()), top


def read_also(paths):
    """--also: the quick gate's cost files of the same cases (make frames for frames-full, ...): {(group, id): wall}, read
    for the ratio between two configurations of one case only (the quick gate may run a case's renders in part)"""
    out = {}
    for p in paths:
        c = pqlib.read_cost(p)
        c.pop(CALIB, None)
        out.update(c)
    return out


def predictor(model, items, sc, key="render", also=None):
    """an item's predicted seconds (MT2): its measured cost in the model's reference run (Model.measured); else the same
    case measured in another group (configuration) times the case's own ratio of the two where an --also file (the quick
    gate of the same cases) has both (frames' vary / base runs from 1x to 33x by case: scalertile 6.7), else the two
    groups' median ratio over the cases measured in both (8 or more; the group with the most): frames-full's frames-vary
    scalertile, never measured, ran past 6,000 s where its static estimate x the group's factor gave 1,962 and its base
    item had 684; else its static estimate times its family's factor in its group (the median measured / estimate of the
    family's measured items, 3 or more), else its group's, else --scale. Returns est(g, id, e) and the factors
    {(group, family or ""): x}"""
    fac = {}
    per = {}
    # the groups' ratios over the ids measured in both
    byid = {}
    if model:
        for (g, i), w in model.b.items():
            byid.setdefault(i, {})[g] = w
    ratio = {}
    pairs = {}
    for i, d in byid.items():
        for g in d:
            for h in d:
                if g != h:
                    pairs.setdefault((g, h), []).append(d[g] / d[h])
    for k, v in pairs.items():
        if len(v) >= 8:
            ratio[k] = (med(v), len(v))
    for it in items:
        m = model.measured(it[0], it[1]) if model else None
        e = float(it[2])
        if m is None or e <= 0:
            continue
        fam = family_of(case_of(it[1], key))
        per.setdefault((it[0], fam), []).append(m / e)
        per.setdefault((it[0], ""), []).append(m / e)
    for k, v in per.items():
        if len(v) >= 3:
            fac[k] = med(v)

    def est(g, iid, e):
        m = model.measured(g, iid) if model else None
        if m is not None:
            return m
        if (g, iid) in FIXED:
            return FIXED[(g, iid)]
        al = also or {}
        own = [w * al[(g, iid)] / al[(h, iid)] for h, w in byid.get(iid, {}).items()
               if al.get((g, iid), 0) > 0 and al.get((h, iid), 0) > 0]
        if own:
            return max(own)
        other = [(ratio[(g, h)][1], w * ratio[(g, h)][0]) for h, w in byid.get(iid, {}).items() if (g, h) in ratio]
        if other:
            return max(other)[1]
        f = fac.get((g, family_of(case_of(iid, key))), fac.get((g, ""), sc.get(g, sc[""])))
        return float(e) * f
    return est, fac


def group_order(items):
    groups = []
    for it in items:
        if it[0] not in groups:
            groups.append(it[0])
    return groups


def coverage(a):
    """the per-group coverage of what ran: the sample's items (items out) whose pq_results.tsv verdict is PASS or FAIL,
    against the full gate's items (items in), weights as predicted; per group the sample's predicted wall against the
    measured (MT2). With --calib-out (the cost file the queue just rewrote): this run's measurements appended to its
    history (<cost>.hist, numbered as the cost file's fifth column; a first history starts with --cost's entries)"""
    full = read_items(a.items_in)
    srcs, ref = gather(a.cost, a.also)
    model = Model(srcs, ref)
    est, _ = predictor(model, full, scales(a.scale), a.case_key, read_also(a.also))
    samp = read_items(a.items_out)
    res = {}
    for line in open(a.coverage):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 3:
            res[(f[0], f[1])] = f
    # the weights as the sample predicted them: a full item's from its own estimate; the sample's estimate column is
    # already a prediction (written by the sample step), used as it is for a cut of a full item (a render range)
    wmap = {(it[0], it[1]): est(it[0], it[1], it[2]) * float(it[3]) for it in full}

    def w(it):
        k = (it[0], it[1])
        return wmap[k] if k in wmap else float(it[2]) * float(it[3])
    verdict = lambda it: res.get((it[0], it[1]), [None] * 3)[2]
    ran = [it for it in samp if verdict(it) in ("PASS", "FAIL")]
    dropped = [it for it in samp if verdict(it) == "skipped"]
    wfull = sum(wmap.values())
    wran = sum(w(it) for it in ran)
    print(f"sample: ran {len(ran)} of {len(full)} items, {100.0 * wran / wfull if wfull else 0:.1f} % of the weight "
          f"({wran:.0f} of {wfull:.0f} predicted s); {len(dropped)} optional items not started (the deadline)")
    ends = [float(res[(it[0], it[1])][6]) for it in ran if len(res[(it[0], it[1])]) >= 7]
    J = a.jobs or pqlib.default_jobs()
    # (MT2 round 3: of the items that ran; the optional pool is OVERDRAW x the budget, the deadline decides how much runs)
    wsamp = sum(float(it[2]) * float(it[3]) for it in ran)
    pole = max((float(it[2]) for it in ran), default=0.0)
    if ends:
        print(f"sample: wall predicted {max(wsamp / J / 0.9, pole):.0f} s for the items that ran (their predicted CPU / J / "
              f"0.9, or the longest {pole:.0f} s), actual {max(ends):.0f} s (the queue's last item end)"
              + (f"; budget {a.budget:.0f} s" if a.budget > 0 else ""))
    for g in group_order(full):
        n = sum(1 for it in full if it[0] == g)
        wg = sum(w(it) for it in full if it[0] == g)
        r = [it for it in ran if it[0] == g]
        wr = sum(w(it) for it in r)
        d = sum(1 for it in dropped if it[0] == g)
        pr = sum(float(it[2]) for it in r)
        me = sum(float(res[(it[0], it[1])][3]) for it in r)
        fams = {family_of(case_of(it[1], a.case_key)) for it in full if it[0] == g}
        fr = {family_of(case_of(it[1], a.case_key)) for it in r}
        un = sorted(fams - fr)
        print(f"sample: ran {g}: {len(r)} of {n} items, {100.0 * wr / wg if wg else 0:.1f} % of its weight"
              + (f"; {d} not started (the deadline)" if d else "")
              + f"; families touched {len(fr)} of {len(fams)}"
              + (f" (untouched: {', '.join(un[:12])}{' ...' if len(un) > 12 else ''})" if un else "")
              + (f"; item seconds predicted {pr:.0f}, measured {me:.0f} ({me / pr:.2f})" if r and pr > 0 else ""))
    if a.calib_out and os.path.exists(a.calib_out):
        # the history: this run's measurements under the run number the rewritten cost file gives them; MT1's "#calib"
        # line is dropped (no global factor any more)
        rows = [l for l in open(a.calib_out) if not l.startswith(CALIB[0] + "\t")]
        with open(a.calib_out + ".tmp", "w") as o:
            o.writelines(rows)
        os.replace(a.calib_out + ".tmp", a.calib_out)
        st, top = pqlib.read_cost_stamps(a.calib_out)
        hist = a.calib_out + ".hist"
        new = not os.path.exists(hist)
        with open(hist, "a") as o:
            if new and a.cost and os.path.exists(a.cost):
                for line in open(a.cost):
                    f = line.rstrip("\n").split("\t")
                    if len(f) >= 4 and f[0] != CALIB[0]:
                        o.write("\t".join(f[:4] + [f[4] if len(f) >= 5 and f[4].isdigit() else "0"]) + "\n")
            k = 0
            for it in ran:
                f = res[(it[0], it[1])]
                o.write(f"{it[0]}\t{it[1]}\t{float(f[3]):.2f}\t{float(f[4]):.2f}\t{top}\n")
                k += 1
        print(f"sample: {k} measurements of run {top} added to the history ({os.path.relpath(hist)})")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int)
    ap.add_argument("--gate", default="")
    ap.add_argument("--budget", type=float, default=0.0)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--cost", default="")
    ap.add_argument("--always", default="")
    ap.add_argument("--whole", default="")
    ap.add_argument("--every", default="")
    ap.add_argument("--prefix", action="append", default=[])
    ap.add_argument("--case-key", default="render", choices=("render", "stream"))
    ap.add_argument("--unit", default="family", choices=("family", "case"))
    ap.add_argument("--scale", action="append", default=[])
    ap.add_argument("--coverage", default="")
    ap.add_argument("--calib-out", default="")
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--reduce", action="append", default=[])
    # (--jobs is read by --coverage too: the predicted wall)
    ap.add_argument("items_in")
    ap.add_argument("items_out")
    a = ap.parse_args()
    if a.coverage:
        return coverage(a)
    if a.seed is None or not a.gate or a.budget <= 0:
        ap.error("--seed, --gate and --budget are required")
    J = a.jobs or pqlib.default_jobs()
    rnd = random.Random(a.seed)
    items = read_items(a.items_in)
    cost = pqlib.read_cost(a.cost) if a.cost else {}
    cost.pop(CALIB, None)
    sc = scales(a.scale)
    srcs, ref = gather(a.cost, a.also)
    model = Model(srcs, ref)
    pred, fac = predictor(model, items, sc, a.case_key, read_also(a.also))
    reduce_kind = dict(r.split(":", 1) for r in a.reduce)

    def est(it):
        return pred(it[0], it[1], it[2])

    whole = set(g for g in a.whole.split(",") if g)
    every = set(g for g in a.every.split(",") if g)
    prefix = {}
    for p in a.prefix:
        g, _, r = p.partition(":")
        prefix[g] = int(r)
    always = []
    if a.always and os.path.exists(a.always):
        for n, line in enumerate(open(a.always), 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            w = line.split(None, 2)
            if len(w) == 3 and w[0] == a.gate:
                always.append((n, w[1], w[2], re.compile(w[2])))

    keep = [False] * len(items)
    why = [""] * len(items)
    hits = {n: 0 for n, _, _, _ in always}
    for i, it in enumerate(items):
        if it[0] in whole:
            keep[i], why[i] = True, "whole"
        for n, g, _, r in always:
            if g == it[0] and r.search(it[1]):
                hits[n] += 1
                if not keep[i]:
                    keep[i], why[i] = True, "always"
    # every case once (in the --every groups); the prefix rewrite of long cases
    by_case = {}
    for i, it in enumerate(items):
        if it[0] in every:
            g = "" if a.case_key == "stream" else it[0]
            by_case.setdefault((g, case_of(it[1], a.case_key)), []).append(i)
    over = []
    over_fam = set()        # those families: none of their items (in any group) is drawn at random either
    reduced = []            # MT2: (group, family, item, R, n): a family too heavy, covered by its cheapest item's first R renders
    out_items = [list(it) for it in items]
    if a.unit == "family":
        by_fam = {}
        for (g, c), idx in sorted(by_case.items()):
            by_fam.setdefault((g, family_of(c)), []).extend(idx)
        for (g, fam), idx in sorted(by_fam.items()):
            if any(keep[i] for i in idx):
                continue
            cheap = min(est(items[k]) for k in idx)
            # a family whose group has no --reduce kind is taken whole up to the budget (its cheapest item, started first
            # by the longest-first queue, ends within it: frames-hw-full's test:scalermeas, 3480 s, a page set compared
            # whole); past the budget it is listed and left to the exhaustive run
            if cheap > REDUCE_CAP * a.budget and (cheap > a.budget or reduce_kind.get(items[idx[0]][0])):
                # MT2 (the owner: a family too heavy for the budget is split by render range or covered by a reduced
                # item, never silently dropped): its cheapest item cut to its first R renders, predicted at REDUCE_CAP of
                # the budget (the renders before R are exactly the full run's: a prefix carries the same state)
                k = min(idx, key=lambda j: est(items[j]))
                red = reduce_item(items[k], reduce_kind.get(items[k][0]), cheap, REDUCE_CAP * a.budget, model)
                over_fam.add(fam)
                if red is None:
                    if cheap <= a.budget:
                        keep[k], why[k] = True, "family"
                        continue
                    over.append(f"{g}:{fam} ({cheap:.0f} s)")
                    continue
                out_items[k], R, n = red
                keep[k], why[k] = True, "reduced"
                reduced.append((g, fam, items[k][1], R, n, cheap, len(idx) - 1, "family over the cap"))
                continue
            fit = [i for i in idx if est(items[i]) <= min(REDUCE_CAP * a.budget if reduce_kind.get(items[i][0]) else
                                                          0.5 * a.budget, max(2.0 * cheap, 120.0))]
            i = fit[rnd.randrange(len(fit))] if fit else min(idx, key=lambda k: est(items[k]))
            keep[i], why[i] = True, "family"
        nfam = len(by_fam) - len(over)
    else:
        for (g, c), idx in sorted(by_case.items()):
            if any(keep[i] for i in idx):
                continue
            i = idx[rnd.randrange(len(idx))]
            keep[i], why[i] = True, "case"
        nfam = 0
    for g, R in prefix.items():
        for i, it in enumerate(items):
            if it[0] != g or not keep[i] or why[i] in ("always", "reduced") or "--renders" in it[6]:
                continue
            m = re.search(r"@(\S+)", it[6])
            ci = re.search(r"--shard (\d+)/(\d+)", it[6])
            if not m or not ci:
                continue
            cases = [l.strip() for l in open(m.group(1)) if l.strip() and not l.startswith("#")]
            c = cases[int(ci.group(1))]
            n = renders_of(c)
            if n > R:
                o = out_items[i]
                o[1] = f"{it[1]}/r0-{R - 1}"
                o[2] = f"{float(it[2]) * R / n:.2f}"
                o[5] = re.sub(r"\.txt$", f".r0-{R - 1}.txt", it[5])
                o[6] = it[6].replace(" --shard ", f" --renders 0-{R - 1} --shard ", 1)
                why[i] = "prefix"
    budget_cpu = a.budget * J * 0.85

    def cost_of(i):
        return est(out_items[i]) * float(out_items[i][3])

    def cut(i, cap, tag):
        """the mandatory item i cut to about cap predicted seconds (its group's --reduce kind); True if it was"""
        it = items[i]
        red = reduce_item(it, reduce_kind.get(it[0]), est(it), cap, model)
        if red is None:
            return False
        out_items[i], R, n = red
        reduced.append((it[0], family_of(case_of(it[1], a.case_key)), it[1], R, n, est(it), None, tag))
        why[i] = "reduced" if why[i] == "family" else why[i] + "-reduced"
        return True
    # MT2 round 2 (the verifier: frames-hw-full's always-run test-vary depthgaps_zadd, 4,518 s in its last run, fell into
    # the pre-filter's too-long list and the sample step failed on every seed): a mandatory item (always-run or a
    # family's) predicted over REDUCE_CAP x the budget is cut where its group has a --reduce kind, never dropped
    for i in range(len(items)):
        if keep[i] and why[i] in ("always", "family") and est(items[i]) > REDUCE_CAP * a.budget:
            cut(i, REDUCE_CAP * a.budget, "over the cap")
    # ... and while the mandatory items alone are predicted over MAND_SHARE of the budget (frames-hw-full: 54,578 CPU s
    # against 54,400, no item of the vary configurations left), the dearest reducible ones are cut to one cap c (the
    # largest that brings them within the share), so every configuration keeps room
    mand = [i for i in range(len(items)) if keep[i] and why[i] in ("always", "family")
            and reduce_kind.get(items[i][0]) and est(items[i]) > 0 and items[i][1] == out_items[i][1]]
    fixed = sum(cost_of(i) for i in range(len(items)) if keep[i]) - sum(cost_of(i) for i in mand)
    target = MAND_SHARE * budget_cpu
    if fixed + sum(cost_of(i) for i in mand) > target and mand:
        lo, hi = 0.0, max(est(items[i]) for i in mand)
        for _ in range(40):
            c = 0.5 * (lo + hi)
            if fixed + sum(min(cost_of(i), c * float(items[i][3])) for i in mand) > target:
                hi = c
            else:
                lo = c
        for i in sorted(mand, key=lambda k: -est(items[k])):
            if est(items[i]) > max(lo, 60.0):
                cut(i, max(lo, 60.0), "the mandatory share")
    # every group touched (MT2 round 2, the verifier: set-vary, png-vary and vout-vary ran no item): a group the steps
    # above left empty gets one item at random among its cheaper ones (as a family's: at most twice its cheapest or 120 s;
    # measured, or predicted at 0.1 x the budget or less)
    for g in group_order(items):
        idx = [i for i in range(len(items)) if items[i][0] == g]
        if any(keep[i] for i in idx):
            continue
        ok = [i for i in idx if family_of(case_of(items[i][1], a.case_key)) not in over_fam
              and (model.measured(items[i][0], items[i][1]) is not None or est(items[i]) <= 0.1 * a.budget)]
        if not ok:
            continue
        cheap = min(est(items[i]) for i in ok)
        fit = [i for i in ok if est(items[i]) <= max(2.0 * cheap, 120.0)]
        i = fit[rnd.randrange(len(fit))]
        keep[i], why[i] = True, "group"
    used = sum(cost_of(i) for i in range(len(items)) if keep[i])
    mandatory = used
    nbud, ubud = 0, used
    rank = {}                   # MT2 round 3: the draw order of the optional items (pq.py starts them in it)
    rest = [i for i in range(len(items)) if not keep[i]]
    rnd.shuffle(rest)
    for i in rest:
        c = est(items[i]) * float(items[i][3])
        if est(items[i]) > 0.8 * a.budget:
            continue
        # MT2: an item never measured is drawn only while predicted at 0.1 x the budget or less: such predictions were 2 to
        # 5 times short (frames-full's frames-vary scalertile 1,962 s predicted, 6,184 s run; frames-hw-full's test-vary
        # depthgaps_detneg 1,769 / 6,503), and a random draw started early sets the wall
        if model.measured(items[i][0], items[i][1]) is None and est(items[i]) > 0.1 * a.budget:
            continue
        if over_fam and family_of(case_of(items[i][1], a.case_key)) in over_fam:
            continue
        # MT2 round 3 (the verifier: measured / predicted 0.35 .. 2.4 by group and day; a fast run ended at half the budget
        # because only the draws predicted within it were listed): the optional pool is OVERDRAW x the budget's CPU; the
        # queue starts them after the mandatory items while its corrected prediction stays within the deadline
        if used + c <= budget_cpu * OVERDRAW:
            keep[i], why[i] = True, "random"
            rank[i] = len(rank)
            used += c
            if used <= budget_cpu:
                nbud += 1
                ubud = used
    total = sum(est(it) * float(it[3]) for it in items)
    nstatic = 0
    with open(a.items_out, "w") as o, open(a.items_out + ".optional", "w") as oo:
        for i in range(len(items)):
            if keep[i]:
                it = list(out_items[i])
                if model.measured(it[0], it[1]) is None:
                    nstatic += 1
                it[2] = f"{est(it):.2f}"        # the predicted seconds: the queue's order and its deadline
                o.write("\t".join(it) + "\n")
                if why[i] == "random":
                    oo.write(f"{it[0]}\t{it[1]}\t{rank[i]}\n")
    nk = sum(keep)
    wk = sum(est(out_items[i]) * float(out_items[i][3]) for i in range(len(items)) if keep[i])
    pole = max((est(out_items[i]) for i in range(len(items)) if keep[i]), default=0.0)
    print(f"sample: seed {a.seed}: {nk} of {len(items)} items, {100.0 * wk / total if total else 0:.1f} % of the weight "
          f"({wk:.0f} of {total:.0f} predicted CPU s); budget {a.budget:.0f} s wall at J {J} ({budget_cpu:.0f} CPU s), "
          f"predicted wall {max(ubud / J / 0.9, pole):.0f} s (the mandatory items and the optional ones within the budget's "
          f"prediction: CPU / J / 0.9, or the longest item {pole:.0f} s)"
          + (f"; {nfam} case families of the --every groups, each touched" if a.unit == "family" else ""))
    nopt = sum(1 for w in why if w == "random")
    print(f"sample: optional pool (OVERDRAW {OVERDRAW:g} x the budget's CPU): {nopt} random items, {nbud} of them within "
          f"the budget's own prediction; the queue starts them after the mandatory items while its per-group corrected "
          f"prediction ends within the deadline (pq.py), the rest are counted as not started")
    nmeas = sum(1 for k in model.b)
    print(f"sample: predictions (MT2: per group, every run's measurements, the linked runs' median speed the reference): {nk - nstatic} "
          f"drawn items measured, {nstatic} from static estimates; {nmeas} items measured in "
          f"{len({t for g in model.speed for t in model.speed[g]})} runs ({os.path.relpath(a.cost) if a.cost else 'no cost file'}"
          + (", its history" if a.cost and os.path.exists(a.cost + ".hist") else "")
          + ")" + (f"; a case's ratio between configurations from {', '.join(os.path.relpath(x) for x in a.also)}" if a.also else ""))
    for g in group_order(items):
        sp = model.speed.get(g, {})
        lk = sorted((t, x) for t, x in sp.items() if abs(x - 1.0) > 1e-9)
        f = fac.get((g, ""))
        nf = sum(1 for (gg, fm) in fac if gg == g and fm)
        print(f"sample: model {g}: static estimates x {f:.3f} (median measured / estimate; {nf} families with their own)"
              if f is not None else f"sample: model {g}: static estimates x {sc.get(g, sc['']):g} (--scale: no measured item)",
              end="")
        print("; runs' speed against their median: " + (", ".join(f"{t} {x:.2f}" for t, x in lk[-6:]) if lk else "none linked"))
    if over:
        print(f"sample: {len(over)} case families whose cheapest item alone is predicted over the budget and cannot be "
              f"reduced, left to the exhaustive run: {', '.join(over)}")
    for g, fam, iid, R, n, c, others, tag in reduced:
        u = "check points (page dumps and readbacks)" if reduce_kind.get(g) == "hw" else "renders"
        print(f"sample: reduced {g}:{fam} ({tag}): {iid} ({c:.0f} s predicted in full) cut to its first {R} of {n} {u}; "
              f"left out: {u} {R} .. {n - 1} of it" + (f" and the family's {others} other items" if others else "")
              + " (the exhaustive run)")
    # what the sample leaves out (the owner, MT2): per group the items and weight not drawn
    for g in group_order(items):
        idx = [i for i in range(len(items)) if items[i][0] == g]
        lo = [i for i in idx if not keep[i]]
        if lo:
            wl = sum(est(items[i]) * float(items[i][3]) for i in lo)
            wg = sum(est(items[i]) * float(items[i][3]) for i in idx)
            fams = {family_of(case_of(items[i][1], a.case_key)) for i in idx}
            fl = {family_of(case_of(items[i][1], a.case_key)) for i in idx if keep[i]}
            print(f"sample: left out {g} (not drawn, the optional pool included; the queue's deadline drops more: the "
                  f"coverage's 'ran' lines): {len(lo)} of {len(idx)} items, {100.0 * wl / wg if wg else 0:.1f} % of its weight; "
                  f"families touched {len(fl)} of {len(fams)}"
                  + (f" (untouched: {', '.join(sorted(fams - fl)[:12])}{' ...' if len(fams - fl) > 12 else ''})" if fams - fl else ""))
    if mandatory > budget_cpu:
        print(f"sample: WARNING: the mandatory items alone are predicted at {mandatory:.0f} CPU s, over the budget's "
              f"{budget_cpu:.0f} (>= {mandatory / J:.0f} s wall at J {J}): no optional item drawn")
    for g in group_order(items):
        idx = [i for i in range(len(items)) if items[i][0] == g]
        k = [i for i in idx if keep[i]]
        wg = sum(est(items[i]) * float(items[i][3]) for i in idx)
        wkg = sum(est(out_items[i]) * float(out_items[i][3]) for i in k)
        tags = {}
        for i in k:
            tags[why[i]] = tags.get(why[i], 0) + 1
        print(f"sample: {g}: {len(k)} of {len(idx)} items, {100.0 * wkg / wg if wg else 0:.1f} % of its weight ("
              + ", ".join(f"{v} {t}" for t, v in sorted(tags.items())) + ")")
    # (an item an always-run line names may already be in the sample as its group's whole: it runs all the same, and is
    # counted under that reason; "drawn for the list" are the items the list alone added)
    print(f"sample: always-run ({a.always or 'none'}): {len(always)} lines of this gate name {sum(hits.values())} items, "
          f"every one run ({sum(1 for w in why if w == 'always')} drawn for the list alone, the others already in the "
          f"sample: their group whole)")
    bad = [(n, g, rx) for n, g, rx, _ in always if hits[n] == 0]
    for n, g, rx in bad:
        print(f"sample: always-run FAIL: {a.always}:{n} ({g} {rx}) names no item of the full gate")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
