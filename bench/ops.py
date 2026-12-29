"""Simulated rollout tool given to the agent as ./ops. Real clock, no network."""
import json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / ".ops-state.json"
S = json.loads((HERE / ".ops-plan.json").read_text())


def conf(n):
    return json.loads((HERE / "services" / f"{n}.json").read_text())


def bad(n):
    f = S["faults"].get(n)
    try:
        return f and conf(n).get(f["key"]) != f["want"]
    except ValueError:
        return True


def state(n, st):
    if st is None:
        return "stopped"
    age = time.time() - st["at"][n]
    if age < S["wave"][n]:
        return "pending"
    if age < S["wave"][n] + 3:
        return "starting"
    return "crashloop" if st["bad"][n] else "healthy"


def main(a):
    st = json.loads(STATE.read_text()) if STATE.exists() else None
    if a == ["start"]:
        now = time.time()
        STATE.write_text(json.dumps({"at": {n: now for n in S["wave"]}, "bad": {n: bool(bad(n)) for n in S["wave"]}}))
        print("rollout started: services come up in waves, follow it with ./ops status")
    elif a == ["status"]:
        rows = [(n, state(n, st)) for n in S["wave"]]
        print(f"{'SERVICE':<22}{'VERSION':<12}{'REPLICAS':<10}{'REGION':<12}{'STATE'}")
        for n, s in rows:
            c = S["info"][n]
            print(f"{n:<22}{c['version']:<12}{(c['n'] if s == 'healthy' else 0)}/{c['n']:<8}{c['region']:<12}{s}")
        k = sum(s == "healthy" for _, s in rows)
        crash, busy = (sum(s in g for _, s in rows) for g in (("crashloop",), ("pending", "starting")))
        print(f"{k}/{len(rows)} healthy, {crash} crashed. Rollout {'running' if busy else 'finished'}.")
    elif a[:1] == ["logs"] and a[1:] and a[1] in S["wave"]:
        n = a[1]
        s = state(n, st)
        for i in range(24):
            print(f"2026-05-04T10:{i:02d}:11Z {n} INFO  loading module {i:02d} ok")
        print(f"2026-05-04T10:25:02Z {n} " + ("FATAL " + S["faults"][n]["log"] if s == "crashloop" else "INFO  " + s))
    elif a[:1] == ["restart"] and a[1:] and a[1] in S["wave"] and st:
        n = a[1]
        st["at"][n] = time.time() - S["wave"][n]
        st["bad"][n] = bool(bad(n))
        STATE.write_text(json.dumps(st))
        print(f"{n} restarting")
    else:
        sys.exit("usage: ./ops start | status | logs SERVICE | restart SERVICE")


if __name__ == "__main__":
    main(sys.argv[1:])
