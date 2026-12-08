#!/usr/bin/env python3
"""pq.py: run a gate's work items on one queue of J workers and merge the verdicts (PLAN 0 rule 8; conventions.md 7.8:
a failing item never stops the others, the merged report decides). It replaces the static --shard k/N slices of
run_shards.sh: a free worker takes the next item, longest first.

    tools/gate/pq.py --name <name> --dir <log dir> [--jobs J] [--cost <file>] [--cancel-group-on-fail]
                     [--optional <file> --deadline <s>] <items file>

The items file, one item a line, tab-separated:

    <group> <id> <estimate> <slots> <kind> <log> <command>

  group     the items' set, reported on its own (a gate step: phase-halt, free-running, fp-add-full, ...)
  id        the item's name in its group, stable from run to run (the cost file's key): a case, case/r3-5, 7/96, ...
  estimate  its cost in seconds when the cost file has none (a static estimate)
  slots     the workers it occupies (1; a build of make -jB or a tool with B threads: B)
  kind      tb: passes iff it exits 0 and its last line ends in ": PASS"; step: passes iff it exits 0
  log       its output, relative to the log dir
  command   run by bash -c in the current folder

A group of one step item prints "<group>: PASS (<wall> s, CPU <c> s)" (or FAIL) instead.
Order: by the cost file's wall seconds of the item in the last run of the same gate (--cost), else the estimate,
largest first. At the end the cost file gets this run's wall and CPU seconds of every item (the groups run replace their
old entries). Prints, per group in order of appearance: each failed item's last 30 lines; the summed "<n> checks, <m>
failures" lines and ": section <name> <n> cases" lines of its logs; "<group>: <n> items, <c> checks, <f> failures (span
<s> s, CPU <c> s; slowest <id> <s> s)" and "<group>: PASS" / "FAIL"; then "<name>: wall <w> s, CPU <c> s, J <j>,
utilisation <u> %, slowest <group> <id> <s> s" and "<name>: PASS" / "FAIL" (the exit code to match: PASS iff every
item passes). <dir>/pq_results.tsv: group, id, verdict, wall, CPU, start, end (seconds from the queue's start) per item.
--cancel-group-on-fail: the first failure of a group drops the group's other items (a mutant's probe: one failure
decides).
--optional <file> --deadline <s> (a sampled full gate's random draws, tools/gate/sample_items.py): an item the file
lists ("<group>\t<id>" lines) starts only while its predicted end (the queue's elapsed seconds + its prio) is within the
deadline; else its verdict is "skipped" (neither a pass nor a failure, not in the cost file), counted in its group's
line ("<k> not started (the deadline)") and in pq_results.tsv. The other items always run. MT2: the predicted seconds the
deadline uses are corrected as the queue goes, per group: times the measured / predicted wall of the group's items
finished so far (5 or more; else of every group's; clipped to 0.3 .. 3), so a box slower or faster than the prediction's
drops or keeps optional items early (a line "<name>: deadline correction ..." at the end). MT2 round 3 (the verifier: a
fast run ended at half the budget, the queue only ever dropped items): the optional items start after every mandatory
one (pqlib tier 1) in their draw order (the optional file's third column), and sample_items.py lists more of them than the budget's prediction
(OVERDRAW), so a run faster than predicted keeps starting them until the deadline instead of running out.
Progress (the owner, MT1; pqlib.Progress): a line "item <i>/<N> <group> <id> elapsed <s> eta <s>" as each item ends
(stdout, and the gate's terminal through P2_PROGRESS_FD); --progress <file> (build/gate/<gate>/progress.txt) overwritten
with one line: the step, items done / total, the last, the running ones, elapsed, the ETA (the remaining predicted
seconds x slots at the rate of the finished ones) and the failures so far.
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pqlib  # noqa: E402

CHK = re.compile(r": (\d+) checks, (\d+) failures$")


def last_lines(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 65536))
            return f.read().decode("utf-8", "replace").splitlines()[-n:]
    except OSError:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items")
    ap.add_argument("--name", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--cost", default="")
    ap.add_argument("--cancel-group-on-fail", action="store_true")
    ap.add_argument("--optional", default="")
    ap.add_argument("--deadline", type=float, default=0.0)
    ap.add_argument("--progress", default="")
    a = ap.parse_args()
    J = a.jobs or pqlib.default_jobs()
    cost = pqlib.read_cost(a.cost) if a.cost else {}
    optional = {}               # (group, id) -> draw rank (third column, else the file's order)
    if a.optional:
        for n, line in enumerate(open(a.optional)):
            f = line.rstrip("\n").split("\t")
            if len(f) >= 2:
                optional[(f[0], f[1])] = float(f[2]) if len(f) >= 3 else float(n)
    items, groups = [], []
    for n, line in enumerate(open(a.items), 1):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t", 6)
        if len(f) != 7 or f[4] not in ("tb", "step"):
            sys.exit(f"pq: {a.items}:{n}: <group> <id> <estimate> <slots> <tb|step> <log> <command>, tab-separated")
        it = {"group": f[0], "id": f[1], "est": float(f[2]), "slots": int(f[3]), "kind": f[4],
              "log": os.path.join(a.dir, f[5]), "cmd": f[6]}
        it["prio"] = cost.get((it["group"], it["id"]), it["est"])
        it["optional"] = (it["group"], it["id"]) in optional
        items.append(it)
        if it["group"] not in groups:
            groups.append(it["group"])
    for it in items:
        os.makedirs(os.path.dirname(it["log"]), exist_ok=True)
    pool = pqlib.Pool(J)
    t0 = time.monotonic()
    nm = lambda it: f"{it['group']} {it['id']}"
    prog = pqlib.Progress(len(items), a.progress, a.name, "item",
                          weights={nm(it): max(1.0, it["prio"]) * it["slots"] for it in items})

    import threading
    obs = {}                    # MT2: group -> [measured wall, predicted] of the items finished
    obs_lock = threading.Lock()

    def corr(g):
        with obs_lock:
            v = obs.get(g)
            if v and v[2] >= 5:
                m, p = v[0], v[1]
            elif sum(x[2] for x in obs.values()) >= 5:
                m, p = sum(x[0] for x in obs.values()), sum(x[1] for x in obs.values())
            else:
                m, p = 0.0, 0.0
        return min(3.0, max(0.3, m / p)) if p > 0 else 1.0

    def job(it):
        def fn():
            it["start"] = time.monotonic() - t0
            if it["optional"] and a.deadline > 0 and it["start"] + it["prio"] * corr(it["group"]) > a.deadline:
                it["verdict"] = "skipped"
                it["end"] = it["start"]
                prog.done(nm(it) + " (skipped: the deadline)", True, weight=max(1.0, it["prio"]) * it["slots"])
                return
            prog.start(nm(it))
            run_item(it)
            if it["verdict"] in ("PASS", "FAIL") and it["prio"] > 0:
                with obs_lock:
                    v = obs.setdefault(it["group"], [0.0, 0.0, 0])
                    v[0] += it["wall"]
                    v[1] += it["prio"]
                    v[2] += 1
            prog.done(nm(it), it["verdict"] in ("PASS", "cancelled"))
        return fn

    def run_item(it):
        st, wall, cpu = pqlib.run_cmd(pool, it["cmd"], it["log"], group=it["group"])
        it["end"] = time.monotonic() - t0
        it["wall"], it["cpu"] = wall, cpu
        if st is None:
            it["verdict"] = "cancelled"
            return
        ok = st == 0
        if ok and it["kind"] == "tb":
            ll = last_lines(it["log"], 1)
            ok = bool(ll) and ll[-1].endswith(": PASS")
        it["verdict"] = "PASS" if ok else "FAIL"
        it["exit"] = st
        if not ok and a.cancel_group_on_fail:
            pool.cancel(it["group"])

    for it in items:
        it.update(verdict="cancelled", wall=0.0, cpu=0.0, start=0.0, end=0.0)
        # MT2 round 3: the optional items after every mandatory one (tier 1), in their draw order (the optional file's
        # third column: a random sample whatever the deadline leaves; longest first had spent the budget on the largest
        # draws, 32 of 297 free-running families touched), so that a fast run keeps starting them until the deadline and a
        # mandatory item never waits behind one
        pool.submit(it["prio"], it["slots"], job(it), group=it["group"], tier=1 if it["optional"] else 0,
                    key=optional[(it["group"], it["id"])] if it["optional"] else None)
    pool.wait()
    wall = time.monotonic() - t0
    ok_all = not pool.errors
    for e in pool.errors:
        print(f"{a.name}: queue error: {e}")
    for g in groups:
        gi = [it for it in items if it["group"] == g]
        checks = fails = 0
        sections = {}
        for it in gi:
            if it["verdict"] == "FAIL":
                print(f"{g}: {'' if it['id'] == '-' else 'item ' + it['id'] + ' '}did not pass (exit {it.get('exit')}; {os.path.relpath(it['log'])}):")
                for l in last_lines(it["log"], 30):
                    print("    " + l)
            try:
                lines = open(it["log"], errors="replace").read().splitlines()
            except OSError:
                lines = []
            for l in reversed(lines):
                m = CHK.search(l)
                if m:
                    checks += int(m.group(1))
                    fails += int(m.group(2))
                    break
            for l in lines:
                if ": section " in l:
                    w = l.split()
                    if len(w) >= 4 and w[3].isdigit():
                        sections[w[2]] = sections.get(w[2], 0) + int(w[3])
        for k in sorted(sections):
            print(f"  section {k} {sections[k]} cases")
        bad = [it for it in gi if it["verdict"] not in ("PASS", "skipped")]
        ok_all = ok_all and not bad
        if len(gi) == 1 and gi[0]["kind"] == "step":
            it = gi[0]
            print(f"{g}: {'PASS' if not bad else 'FAIL'} ({it['wall']:.1f} s, CPU {it['cpu']:.1f} s"
                  + (f", exit {it.get('exit')}" if bad else "") + ")")
            continue
        cancelled = sum(1 for it in gi if it["verdict"] == "cancelled")
        skipped = sum(1 for it in gi if it["verdict"] == "skipped")
        gr = [it for it in gi if it["verdict"] != "skipped"] or gi
        span = max(it["end"] for it in gr) - min(it["start"] for it in gr) if gr else 0.0
        cpu = sum(it["cpu"] for it in gr)
        slow = max(gr, key=lambda it: it["wall"])
        extra = (f", {cancelled} cancelled" if cancelled else "") + \
            (f", {skipped} not started (the deadline)" if skipped else "")
        print(f"{g}: {len(gi) - skipped} items, {checks} checks, {fails} failures (span {span:.1f} s, CPU {cpu:.1f} s; slowest "
              f"{slow['id']} {slow['wall']:.1f} s{extra})")
        print(f"{g}: {'PASS' if not bad else 'FAIL'}")
    with open(os.path.join(a.dir, "pq_results.tsv"), "w") as f:
        for it in items:
            f.write(f"{it['group']}\t{it['id']}\t{it['verdict']}\t{it['wall']:.2f}\t{it['cpu']:.2f}\t{it['start']:.2f}\t"
                    f"{it['end']:.2f}\n")
    if a.cost:
        pqlib.write_cost(a.cost, [(it["group"], it["id"], it["wall"], it["cpu"]) for it in items
                                  if it["verdict"] in ("PASS", "FAIL")], set(groups))
    if a.deadline > 0:
        print(f"{a.name}: deadline correction (measured / predicted wall): " + ", ".join(
            f"{g} {v[0] / v[1]:.2f} ({v[2]} items)" for g, v in obs.items() if v[1] > 0))
    cpu = sum(it["cpu"] for it in items)
    slow = max(items, key=lambda it: it["wall"]) if items else None
    util = 100.0 * cpu / (wall * J) if wall > 0 else 0.0
    print(f"{a.name}: wall {wall:.1f} s, CPU {cpu:.1f} s, J {J}, utilisation {util:.0f} %"
          + (f", slowest {slow['group']}{'' if slow['id'] == '-' else ' ' + slow['id']} {slow['wall']:.1f} s"
             if slow else ""))
    print(f"{a.name}: {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
