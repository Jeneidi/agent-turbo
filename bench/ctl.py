"""Simulated fleet controller given to the agent of the deploy tasks. Real clock, no network.
python3 ctl.py apply [UNIT] | get units | describe UNIT"""
import json, sys, time, tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN, STATE = json.loads((HERE / ".ctl-plan.json").read_text()), HERE / ".ctl-state.json"


def fault(u):
    """Why this unit cannot run with its settings now, or None."""
    f = PLAN["faults"].get(u)
    try:
        s = tomllib.loads((HERE / "units" / u / "settings.toml").read_text())
        return f["event"] if f and s[f["table"]].get(f["key"]) != f["want"] else None
    except (tomllib.TOMLDecodeError, KeyError) as e:
        return f"settings.toml cannot be read: {e!r}"


def phase(u, st):
    if u not in st:
        return "Absent"
    age = time.time() - st[u]["at"]
    if age < 2 + PLAN["units"][u]["slow"]:
        return "Progressing"
    if st[u]["fault"]:
        return "Failed"
    need = PLAN["units"][u]["needs"]
    if need and phase(need, st) != "Ready":
        return "Blocked"
    return "Ready"


def main(a):
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    units = PLAN["units"]
    if a[:1] == ["apply"] and len(a) <= 2 and set(a[1:]) <= set(units):
        for u in a[1:] or units:
            st[u] = {"at": time.time(), "fault": fault(u)}
        STATE.write_text(json.dumps(st))
        print(f"applied {len(a[1:] or units)} unit(s)")
    elif a == ["get", "units"]:
        for zone in sorted({x["zone"] for x in units.values()}):
            print(f"[{zone}]")
            for u, x in units.items():
                if x["zone"] == zone:
                    print(f"  {u:<20} phase={phase(u, st):<12} image={x['image']}")
    elif a[:1] == ["describe"] and len(a) == 2 and a[1] in units:
        u, x = a[1], units[a[1]]
        print(f"Unit:   {u}\nZone:   {x['zone']}\nImage:  {x['image']}\nNeeds:  {x['needs'] or '-'}\nPhase:  {phase(u, st)}\nEvents:")
        for i, t in enumerate(("Scheduled on node", "Pulled image", "Created container", "Started container", "Mounted settings", "Probe configured")):
            print(f"  Normal   {t} ({i + 1}s)")
        p = phase(u, st)
        if p == "Failed":
            print(f"  Warning  {st[u]['fault']}")
        elif p == "Blocked":
            print(f"  Warning  waiting for {x['needs']}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
