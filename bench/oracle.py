"""Prove every task is solvable and every check is strict: the untouched workspace must fail and a scripted correct answer must pass."""
import json, subprocess, sys, tempfile, time
from pathlib import Path

import tasks

data, bad = sys.argv[1], 0
for tid in tasks.ids("dev") + tasks.ids("final") + tasks.ids("followup"):
    fam, name = tid.split("/")
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "work"
        tasks.build(tid, w, data)
        before = tasks.check(tid, w, data)[0]
        if fam == "repair":
            for m in tasks.pick_mutations(name, data):
                (w / m[0]).write_text((tasks.repo(name, data) / m[0]).read_text())
        elif fam == "logs":
            L = tasks.log_lines(name, data)
            (w / "answers.json").write_text(json.dumps({k: f(L) for k, (_, f) in tasks.log_specs()[name].items()}))
            (w / "summary.txt").write_text("x")
        elif fam == "forms":
            rec = tasks.form_records(name)
            (w.parent / "db.json").write_text(json.dumps([{"code": str(i), **r} for i, r in enumerate(rec)]))
            (w / "confirmations.json").write_text(json.dumps({r["full_name"]: str(i) for i, r in enumerate(rec)}))
        elif name.startswith("policy"):
            give, want = tasks.policy_configs(name)
            for i, s in enumerate(want):
                (w / "services" / s / f"config.{tasks.kind(i)}").write_text(tasks.dump(want[s], tasks.kind(i)))
            ch = {s: sorted(k for k in want[s] if want[s][k] != give[s].get(k)) for s in want}
            (w / "changes.json").write_text(json.dumps({s: k for s, k in ch.items() if k}))
        else:
            for s, f in tasks.ops_plan(name)["faults"].items():
                p = w / "services" / f"{s}.json"
                p.write_text(json.dumps({**json.loads(p.read_text()), f["key"]: f["want"]}))
            subprocess.run([sys.executable, "ops", "start"], cwd=w, capture_output=True)
            time.sleep(19.5)
            (w / "report.json").write_text(json.dumps({s: f["key"] for s, f in tasks.ops_plan(name)["faults"].items()}))
        after, why = tasks.check(tid, w, data)
        if before or not after:
            bad += 1
        print(tid, "ok" if after and not before else f"BROKEN before={before} after={after} {why}", flush=True)
sys.exit(bool(bad))
