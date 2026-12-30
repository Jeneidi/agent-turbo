"""Prove every task is solvable and every check is strict: the untouched workspace must fail and a scripted correct answer must pass.
oracle.py DATA_DIR [dev|final]"""
import json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

import issues, tasks, webforms

data, bad = str(Path(sys.argv[1]).resolve()), 0
for tid in tasks.ids("dev") + tasks.ids("final") if len(sys.argv) < 3 else tasks.ids(sys.argv[2]):
    fam, name = tid.split("/")
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "work"
        tasks.build(tid, w, data)
        try:
            before = tasks.check(tid, w, data)[0]
        except (OSError, ValueError):                # an answer file is missing
            before = False
        if fam == "everyday":                        # its author's own runs showed that each can be solved, there is no scripted answer
            bad += before
            print(tid, "BROKEN passes untouched" if before else "untouched fails", flush=True)
            continue
        if fam == "repair":
            for m in tasks.pick_mutations(name, data):
                (w / m[0]).write_text((tasks.repo(name, data) / m[0]).read_text())
        elif fam == "logs":
            L = tasks.log_lines(name, data)
            (w / "answers.json").write_text(json.dumps({k: f(L) for k, (_, f) in tasks.log_specs()[name].items()}))
            (w / "summary.txt").write_text("x")
        elif fam == "issue":
            issues.apply(issues.load(name, data)["patch"], w)
        elif fam == "exercise":
            shutil.copy(Path(data) / "polyglot/python/exercises/practice" / name / ".meta/example.py", w / f"{name.replace('-', '_')}.py")
        elif fam == "deploy":
            faults = tasks.deploy_plan(name)["faults"]
            for u, f in faults.items():
                c = json.loads(json.dumps(tasks.FINE))
                c[f["table"]][f["key"]] = f["want"]
                (w / "units" / u / "settings.toml").write_text(tasks.toml(c))
            subprocess.run([sys.executable, "ctl.py", "apply"], cwd=w, capture_output=True)
            time.sleep(20)
            (w / "incident.csv").write_text("unit,setting,old,new\n" + "".join(f"{u},{f['table']}.{f['key']},{f['is']},{f['want']}\n" for u, f in sorted(faults.items())))
        elif fam in tasks.BROWSER:
            rec = [{"code": str(i), **r} for i, r in enumerate(tasks.form_records(name))] if fam == "wizard" else \
                [{"code": str(i), "fields": {k: [Path(v).name] if isinstance(v, str) else v for k, v in x[1].items()}} for i, x in enumerate(webforms.people(name, data, webforms.shape_of(name, data)))]
            (w.parent / "db.json").write_text(json.dumps(rec))
            (w / "references.json").write_text(json.dumps([x["code"] for x in rec]))
        elif name.startswith("policy"):
            give, want = tasks.policy_configs(name)
            for i, s in enumerate(want):
                (w / "services" / s / f"config.{tasks.kind(i)}").write_text(tasks.dump(want[s], tasks.kind(i)))
            ch = {s: tasks.changed(give[s], want[s]) for s in want}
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
