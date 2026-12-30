"""Run turbo-form itself, without a model, on the 18 development forms: form_check.py [PATH_TO_TURBO_FORM]
The map from question to column is given, so this tests filling, moving on and sending, not the matching of names. Needs agent-browser."""
import json, os, re, socket, subprocess, sys, tempfile, time
from pathlib import Path

import tasks, webforms

HERE = Path(__file__).resolve().parent
tool = sys.argv[1] if len(sys.argv) > 1 else HERE.parent / "bin/turbo-form"
names, passed = tasks.SPLIT["dev"]["wizard"], 0
for name in names:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as d:
        box = Path(d).resolve()
        w = box / "work"
        tasks.build("wizard/" + name, w, "", port)
        (box / "browser.json").write_text("{}")
        env = {**os.environ, "AGENT_BROWSER_SESSION": f"form-check-{port}", "AGENT_BROWSER_CONFIG": str(box / "browser.json"), "TMPDIR": str(box)}
        site = subprocess.Popen([sys.executable, HERE / "site.py", str(port), box / "form.json", box / "db.json"])
        time.sleep(.6)
        data = next(w.glob("records.*"))
        cols = set(json.loads(data.read_text())[0]) if data.suffix == ".json" else set(data.read_text().split("\n")[0].strip().split(","))
        args, codes = ["--url", f"http://127.0.0.1:{port}/", "--map", json.dumps({q: c for q, c in webforms.columns(name).items() if c in cols})], []
        for _ in range(8):                                 # it shows doubtful points once and goes on with --resume
            r = subprocess.run([tool, data, *args, "--submit"], env=env, capture_output=True, text=True)
            codes += re.findall(r"code is (\w+)", r.stdout)
            again = re.search(r"--resume (\d)", r.stdout)
            if r.returncode != 3 or not again:
                break
            args = ["--resume", again[1]]
        (w / "references.json").write_text(json.dumps(codes))
        ok, why = tasks.check("wizard/" + name, w, "")
        passed += ok
        print(name, "ok" if ok else f"FAILED {why} {(r.stdout + r.stderr)[-300:]}", flush=True)
        subprocess.run(["agent-browser", "close"], env=env, capture_output=True)
        site.kill(); site.wait()
print(f"{passed} of {len(names)}")
sys.exit(passed < len(names))
