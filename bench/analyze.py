"""Summarise runs: python3 bench/analyze.py ROWS.jsonl [--base none] [--new v2]"""
import argparse, collections, json, random

# list prices in dollars per million tokens: input, 1 hour cache write, cache read, output
PRICE = {"claude-haiku-5-5": (.1, .2, .01, .5)}


def tokens(r): return r["input"] + r["cache_write"] + r["cache_read"] + r["output"]


def load(path):
    with open(path) as f:
        rows = [json.loads(l) for l in f]
    by = collections.defaultdict(list)
    for r in rows:
        by[r["arm"], r["task"]].append(r)
    return rows, by


def per_pass(by, arm, tasks, f):
    rs = [r for t in tasks for r in by[arm, t]]
    return sum(map(f, rs)) / max(1, sum(r["ok"] for r in rs))


def saving(by, base, new, tasks, f, n=10000):
    """1 - new/base for the amount spent per passed task, with a bootstrap over whole tasks."""
    point = lambda ts: 1 - per_pass(by, new, ts, f) / per_pass(by, base, ts, f)
    rng = random.Random(0)
    # sums per task first, so each resample is cheap
    s = {(a, t): (sum(map(f, by[a, t])), sum(r["ok"] for r in by[a, t])) for a in (base, new) for t in tasks}
    out = []
    for _ in range(n):
        ts = rng.choices(tasks, k=len(tasks))
        v = [sum(s[a, t][0] for t in ts) / max(1, sum(s[a, t][1] for t in ts)) for a in (new, base)]
        out.append(1 - v[0] / v[1])
    out.sort()
    return point(tasks), out[int(.025 * n)], out[int(.975 * n)]


MEASURES = {"tokens": tokens, "listed cost": lambda r: r["listed_usd"], "requests": lambda r: r["requests"], "output tokens": lambda r: r["output"], "seconds": lambda r: r["seconds"]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("rows"); p.add_argument("--base", default="none"); p.add_argument("--new", default="v2"); p.add_argument("--drop", default="", help="tasks to leave out, comma separated")
    a = p.parse_args()
    rows, by = load(a.rows)
    drop = set(filter(None, a.drop.split(",")))
    by = collections.defaultdict(list, {k: v for k, v in by.items() if k[1] not in drop})
    arms = sorted({r["arm"] for r in rows}, key=["none", "efficient", "v1", "v2"].index)
    tasks = sorted({t for _, t in by} - {t for t in {t for _, t in by} for m in arms if (m, t) not in by})
    print(f"{len(rows)} runs, {len(tasks)} tasks, listed cost ${sum(r['listed_usd'] for r in rows):.2f}")
    print(f"{'arm':<11}{'passed':<10}" + "".join(f"{m + ' / pass':<22}" for m in MEASURES))
    for m in arms:
        rs = [r for t in tasks for r in by[m, t]]
        print(f"{m:<11}{str(sum(r['ok'] for r in rs)) + '/' + str(len(rs)):<10}" + "".join(f"{per_pass(by, m, tasks, f):<22,.4g}" if k != "tokens" else f"{per_pass(by, m, tasks, f):<22,.0f}" for k, f in MEASURES.items()))
    for base in [b for b in arms if b != a.new]:
        print(f"\n{a.new} against {base}, saving per passed task [95% interval over tasks]")
        for k, f in MEASURES.items():
            print(f"  {k:<14}" + "{:6.1%} [{:.1%}, {:.1%}]".format(*saving(by, base, a.new, tasks, f)))
        for fam in sorted({t.split("/")[0] for t in tasks}):
            ts = [t for t in tasks if t.startswith(fam)]
            print(f"  tokens, {fam:<8}" + "{:6.1%} [{:.1%}, {:.1%}]".format(*saving(by, base, a.new, ts, tokens)))


if __name__ == "__main__":
    main()
