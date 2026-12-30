"""Summarise runs: python3 bench/analyze.py ROWS.jsonl [--first]"""
import argparse, collections, json, math, random, statistics

# list prices in dollars per million tokens: input, 1 hour cache write, cache read, output
PRICE = {"claude-haiku-5-5": (.1, .2, .01, .5), "claude-sonnet-5-6": (2, 4, .1, 10)}


def tokens(r): return r["input"] + r["cache_write"] + r["cache_read"] + r["output"]


def load(path, first=False):
    """The runs that count. first: as they were graded before the corrections in PLAN.md, with the runs that were replaced later."""
    with open(path) as f:
        rows = [json.loads(l) for l in f]
    rows = [{**r, "ok": r.get("ok_first", r["ok"])} for r in rows if not r.get("rerun")] if first else [r for r in rows if not r.get("void")]
    for r in rows:                      # a run that was stopped at the time limit reports no cost, so work it out
        if not r["listed_usd"] and r["model"] in PRICE:
            r["listed_usd"] = sum(r[k] * p for k, p in zip(("input", "cache_write", "cache_read", "output"), PRICE[r["model"]])) / 1e6
    by = collections.defaultdict(list)
    for r in rows:
        by[r["arm"], r["task"]].append(r)
    return rows, by


def per_pass(by, arm, tasks, f):
    rs = [r for t in tasks for r in by[arm, t]]
    return sum(map(f, rs)) / max(1, sum(r["ok"] for r in rs))


def unit(t):
    """What a task is an independent sample of: a form page, a package, a data file, or one of the templates that make the ops tasks."""
    fam, name = t.split("/")
    return fam + "/" + (name.rstrip("0123456789") if fam in ("ops", "deploy", "repair", "wizard") else name)


def even(by, base, new, tasks, f, n=10000):
    """The same saving with every task counting the same: one minus the geometric mean of the ratios of spending per run."""
    logs = [math.log(sum(map(f, by[new, t])) / len(by[new, t]) / (sum(map(f, by[base, t])) / len(by[base, t]))) for t in tasks]
    rng = random.Random(0)
    out = sorted(1 - math.exp(statistics.fmean(rng.choices(logs, k=len(logs)))) for _ in range(n))
    return 1 - math.exp(statistics.fmean(logs)), out[int(.025 * n)], out[int(.975 * n)]


def saving(by, base, new, tasks, f, n=10000, groups=False):
    """1 - new/base for the amount spent per passed task, with a bootstrap over whole tasks, or over groups of related tasks."""
    point = lambda ts: 1 - per_pass(by, new, ts, f) / per_pass(by, base, ts, f)
    rng = random.Random(0)
    units = {}
    for t in tasks:
        units.setdefault(unit(t), []).append(t)
    # sums per task first, so each resample is cheap
    s = {(a, t): (sum(map(f, by[a, t])), sum(r["ok"] for r in by[a, t])) for a in (base, new) for t in tasks}
    out = []
    for _ in range(n):
        ts = rng.choices(tasks, k=len(tasks)) if not groups else [t for g in rng.choices(list(units.values()), k=len(units)) for t in g]
        v = [sum(s[a, t][0] for t in ts) / max(1, sum(s[a, t][1] for t in ts)) for a in (new, base)]
        out.append(1 - v[0] / v[1])
    out.sort()
    return point(tasks), out[int(.025 * n)], out[int(.975 * n)]


MEASURES = {"tokens": tokens, "listed cost": lambda r: r["listed_usd"], "requests": lambda r: r["requests"], "output tokens": lambda r: r["output"], "seconds": lambda r: r["seconds"]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("rows"); p.add_argument("--base", default="none"); p.add_argument("--new", default="v5"); p.add_argument("--drop", default="", help="tasks to leave out, comma separated"); p.add_argument("--first", action="store_true", help="use the first grading")
    a = p.parse_args()
    rows, by = load(a.rows, a.first)
    drop = set(filter(None, a.drop.split(",")))
    by = collections.defaultdict(list, {k: v for k, v in by.items() if k[1] not in drop})
    arms = sorted({r["arm"] for r in rows}, key=lambda m: (["none", "efficient", "trimmed", "short", "strip", "v2", "v3", "v4", "installed", "v5"].index(m.split("-")[0]), m))
    tasks = sorted({t for _, t in by} - {t for t in {t for _, t in by} for m in arms if "-" not in m and (m, t) not in by})
    print(f"{len(rows)} runs, {len(tasks)} tasks, listed cost ${sum(r['listed_usd'] for r in rows):.2f}")
    print(f"{'arm':<11}{'passed':<10}" + "".join(f"{m + ' / pass':<22}" for m in MEASURES))
    for m in [m for m in arms if "-" not in m]:
        rs = [r for t in tasks for r in by[m, t]]
        print(f"{m:<11}{str(sum(r['ok'] for r in rs)) + '/' + str(len(rs)):<10}" + "".join(f"{per_pass(by, m, tasks, f):<22,.4g}" if k != "tokens" else f"{per_pass(by, m, tasks, f):<22,.0f}" for k, f in MEASURES.items()))
    show = lambda x: "{:6.1%} [{:.1%}, {:.1%}]".format(*x)
    fams = sorted({t.split("/")[0] for t in tasks})
    for base in [b for b in arms if b != a.new and not b.startswith(a.new + "-")]:
        print(f"\n{a.new} against {base}, saving per passed task [95% interval over tasks]")
        for k, f in MEASURES.items():
            print(f"  {k:<30}" + show(saving(by, base, a.new, tasks, f)))
        print(f"  {'tokens, over related groups':<30}" + show(saving(by, base, a.new, tasks, tokens, groups=True)))
        for k in ("tokens", "listed cost"):
            print(f"  {k + ', every task equal':<30}" + show(even(by, base, a.new, tasks, MEASURES[k])))
            ts = [t for t in tasks if not t.startswith(("webform", "wizard"))]
            if ts and len(ts) < len(tasks):
                print(f"  {k + ', without forms':<30}" + show(saving(by, base, a.new, ts, MEASURES[k])))
        for fam in fams:
            ts = [t for t in tasks if t.startswith(fam + "/")]
            passed = [f"{sum(r['ok'] for t in ts for r in by[m, t])}/{sum(len(by[m, t]) for t in ts)}" for m in (base, a.new)]
            print(f"  {fam:<9} tokens " + show(saving(by, base, a.new, ts, tokens)) + "  cost " + show(saving(by, base, a.new, ts, MEASURES["listed cost"])) + f"  passed {passed[0]} -> {passed[1]}")
    for part in sorted({r["arm"] for r in rows if r["arm"].startswith(a.new + "-")}):      # one part taken out, on the tasks where it was
        ts = sorted({t for m, t in by if m == part})
        print(f"\nwithout {part.split('-')[1]:<6} {len(ts)} tasks: tokens per pass {per_pass(by, a.new, ts, tokens):,.0f} -> {per_pass(by, part, ts, tokens):,.0f}, "
              f"passed {sum(r['ok'] for t in ts for r in by[a.new, t])} -> {sum(r['ok'] for t in ts for r in by[part, t])} of {sum(len(by[part, t]) for t in ts)}, this part saves {show(saving(by, part, a.new, ts, tokens))}, "
              f"cost {show(saving(by, part, a.new, ts, MEASURES['listed cost']))}")


if __name__ == "__main__":
    main()
