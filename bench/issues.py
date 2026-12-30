"""Real GitHub issues from real Python projects (nebius/SWE-rebench, CC BY 4.0). The project's own later tests decide.

issues.py DATA_DIR [ID ...]   download the listed issues (default: every issue in issues.json) and make one environment for each
"""
import hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://datasets-server.huggingface.co/filter?"


def get(url, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "agent-turbo-bench"}), timeout=90) as r:
                return r.read()
        except OSError as e:
            if i == tries - 1:
                raise
            time.sleep(75 if getattr(e, "code", 0) == 429 else 4 * (i + 1))      # 429: too many requests


def rows(ids):
    """The dataset rows, eight per request, because the server limits how often one may ask."""
    assert all(re.fullmatch(r"[\w.-]+", i) for i in ids)
    # by project and number: the server answers some full ids, such as scipp__plopp-445, with an error
    one = lambda i: "\"repo\"='{}' AND \"instance_id\" LIKE '%-{}'".format(i.rsplit("-", 1)[0].replace("__", "/", 1), i.rsplit("-", 1)[1])
    out = {}
    for k in range(0, len(ids), 8):
        q = urllib.parse.urlencode({"dataset": "nebius/SWE-rebench", "config": "default", "split": "filtered", "length": 100, "where": " OR ".join(map(one, ids[k:k + 8]))})
        out.update({r["row"]["instance_id"]: r["row"] for r in json.loads(get(API + q))["rows"]})
        time.sleep(15 if k + 8 < len(ids) else 0)
    return out


def pins(r):
    """The published environment without the project itself, which would hand over a second copy of the code."""
    name = r["repo"].split("/")[1].lower().replace("_", "-")
    lines = [l.strip() for l in r["requirements"].splitlines()]
    return [l for l in lines if re.match(r"[\w.\[\]-]+(==|$)", l) and l.split("==")[0].lower().replace("_", "-") not in (name, "pip", "setuptools", "wheel")]


KEPT = ("instance_id", "repo", "base_commit", "problem_statement", "patch", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS", "license_name")


def print_of(row, packages):
    """Fingerprint of everything that is used from a published issue."""
    return hashlib.sha256(json.dumps([{k: row[k] for k in KEPT}, packages], sort_keys=True).encode()).hexdigest()


def prepare(iid, data, r):
    home = Path(data) / "issues" / iid
    if (home / "ready").exists():
        return home
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    known = json.loads((HERE / "issues.json").read_text())         # the fingerprints are in the order of the ids
    if print_of(r, pins(r)) != dict(zip(known["ids"], known["sha256"], strict=True)).get(iid):
        raise SystemExit(f"{iid} is not the issue that was read and tested for this benchmark: it is new, or the published text or code has changed. Not used.")
    assert re.fullmatch(r"[\w.-]+/[\w.-]+", r["repo"]) and re.fullmatch(r"[0-9a-f]{40}", r["base_commit"]) and re.fullmatch(r"[0-9.]+", r["install_config"]["python"])
    (home / "repo.tgz").write_bytes(get(f"https://codeload.github.com/{r['repo']}/tar.gz/{r['base_commit']}"))
    with tarfile.open(home / "repo.tgz") as t:
        t.extractall(home / "x", filter="data")
    next((home / "x").iterdir()).rename(home / "repo")
    (home / "repo.tgz").unlink(); (home / "x").rmdir()
    (home / "row.json").write_text(json.dumps({k: r[k] for k in KEPT}))
    (home / "pins.txt").write_text("\n".join(pins(r)))
    subprocess.run(["uv", "venv", "-q", "--python", r["install_config"]["python"], home / "venv"], check=True)
    # ready-built packages only, so no setup script of a stranger runs
    subprocess.run(["uv", "pip", "install", "-q", "--only-binary", ":all:", "--no-deps", "--python", home / "venv/bin/python", "-r", home / "pins.txt"], check=True, capture_output=True, text=True, timeout=400)
    (home / "ready").write_text("")
    return home


def load(iid, data):
    return json.loads((Path(data) / "issues" / iid / "row.json").read_text())


def apply(patch, root):
    subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=patch, cwd=root, text=True, check=True, capture_output=True, env={**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(root).parent)})


SANDBOX = "/usr/bin/sandbox-exec"
CLOSED = False       # True in the process that judges a run: it is in a sandbox as a whole, and macOS does not start one inside another


def need_a_sandbox():
    """True when macOS can confine a command. Elsewhere nothing runs, unless the user says that this is a container made for it."""
    if Path(SANDBOX).exists():
        return True
    if os.environ.get("AGENT_TURBO_IN_CONTAINER") != "1":
        raise SystemExit("This runs code by strangers and there is no macOS sandbox here. Start it in a container without your files, keys or network, and set AGENT_TURBO_IN_CONTAINER=1 there.")
    return False


def inside(root, name):
    """root/name, or an error if a published path leaves the folder, also through a link."""
    p, top = Path(root) / name, Path(root).resolve()
    if name.startswith(("/", "-")) or ".." in Path(name).parts or not all(x.resolve().is_relative_to(top) for x in (p.parent, p)):
        raise ValueError(f"unsafe path in the published data: {name!r}")
    return p


def take(src, dst, ignore=None):
    """Copy a published file or folder. A link that leads out of it is an error, because it would bring in a file of yours."""
    src, dst = Path(src), Path(dst)
    top = src.resolve()
    if src.is_symlink() or any(p.is_symlink() and not p.resolve().is_relative_to(top) for p in src.rglob("*")):
        raise ValueError(f"unsafe link in the published data: {src}")
    if src.is_dir():
        return shutil.copytree(src, dst, dirs_exist_ok=True, symlinks=True, ignore=ignore)
    dst.unlink(missing_ok=True)                 # never write through what is there
    return shutil.copy(src, dst, follow_symlinks=False)


def jail(box, *more, read=()):
    """macOS sandbox: this code comes from strangers or from a model, so it gets no network and writes only to its own folder."""
    if CLOSED or not need_a_sandbox():
        return []
    ok, see = (" ".join(f'(subpath "{Path(p).resolve()}")' for p in ps) for ps in ((box, *more), read))
    return [SANDBOX, "-p", f'(version 1)(allow default)(deny lsopen)(deny appleevent-send)(deny job-creation)(deny network*)(allow network-bind network-inbound (local ip "localhost:*"))(allow network-outbound (remote ip "localhost:*") (remote unix-socket))(deny file-write*)(allow file-write* {ok} (subpath "/dev"))'
            f'(deny file-read-data (subpath "{Path.home()}"))(allow file-read-data {ok} {see} (subpath "{Path.home()}/.local/share/uv/python") (regex #"/venv/(bin|lib|pyvenv)"))']


def confined(cmd, root, seconds):
    """Run a command on code by strangers: in the sandbox, with none of the caller's variables."""
    with tempfile.TemporaryDirectory() as d:
        env = {"PATH": os.environ["PATH"], "HOME": d, "TMPDIR": d, "PYTHONPATH": f"src:.:{HERE}/offline", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "en_US.UTF-8"}
        return subprocess.run(jail(root, d, read=[HERE / "offline"]) + cmd, cwd=root, env=env, capture_output=True, text=True, timeout=seconds)


def run_tests(iid, root, data):
    """Outcome of every test in the files that the fix touched."""
    r = load(iid, data)
    files = sorted({t.split("::")[0] for t in r["FAIL_TO_PASS"] + r["PASS_TO_PASS"]})
    for f in files:
        inside(root, f)
    cmd = [str(Path(data) / "issues" / iid / "venv/bin/python"), "-m", "pytest", "-q", "--no-header", "-rA", "--tb=no", "-p", "no:cacheprovider", "-W", "ignore::DeprecationWarning"] + files
    try:
        p = confined(cmd, root, 900)
    except subprocess.TimeoutExpired:
        return {}
    out = {}
    for how, name in re.findall(r"^(PASSED|FAILED|ERROR) (\S+)", p.stdout, re.M):       # the published names stop at a space, so several cases can share one
        out[name] = how if out.get(name, "PASSED") == "PASSED" else out[name]
    return out


def with_tests(iid, src, dst, data):
    """src with the test files as they are after the real fix."""
    shutil.copytree(src, dst, dirs_exist_ok=True, symlinks=True)
    r = load(iid, data)
    clean = Path(data) / "issues" / iid / "repo"
    for f in re.findall(r"^diff --git a/(\S+) b/", r["test_patch"], re.M):       # undo what the agent did to these files
        old, new = inside(clean, f), inside(dst, f)
        new.unlink(missing_ok=True)
        if old.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            take(old, new)
    apply(r["test_patch"], dst)


def wanted(iid, data):
    """The published tests that the real fix passes on this machine. Saved by vet()."""
    return json.loads((HERE / "issues.json").read_text())["tests"].get(iid) or json.loads((Path(data) / "issues" / iid / "want.json").read_text())


def vet(iid, data):
    """True when the published fix makes the failing tests pass here, and they fail without it."""
    r, home = load(iid, data), Path(data) / "issues" / iid
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        with_tests(iid, home / "repo", d / "a", data)
        before = run_tests(iid, d / "a", data)
        apply(r["patch"], d / "a")
        t = time.time()
        after = run_tests(iid, d / "a", data)
        secs = time.time() - t
        again = run_tests(iid, d / "a", data)
    good = lambda o, ts: [t for t in ts if o.get(t) == "PASSED"]
    f2p, p2p = r["FAIL_TO_PASS"], [t for t in good(after, r["PASS_TO_PASS"]) if again.get(t) == "PASSED"]
    (home / "want.json").write_text(json.dumps({"fix": f2p, "keep": p2p}))
    return bool(f2p) and len(good(after, f2p)) == len(good(again, f2p)) == len(f2p) and not good(before, f2p) and len(p2p) >= .9 * len(r["PASS_TO_PASS"]) and secs < 90


def check(iid, w, data):
    want = wanted(iid, data)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        with_tests(iid, w, d / "a", data)
        got = run_tests(iid, d / "a", data)
    bad = {k: [t for t in want[k] if got.get(t) != "PASSED"] for k in ("fix", "keep")}
    return not bad["fix"] and not bad["keep"], f"not fixed: {bad['fix'][:3]} broken: {bad['keep'][:3]}"


if __name__ == "__main__":
    known = json.loads((HERE / "issues.json").read_text())
    ids = sys.argv[2:] or known["ids"]
    new = rows([i for i in ids if not (Path(sys.argv[1]) / "issues" / i / "ready").exists()])
    for i in ids:
        prepare(i, sys.argv[1], new.get(i))
        if i not in known["tests"] and not (Path(sys.argv[1]) / "issues" / i / "want.json").exists():      # the final tasks have a fixed list of tests, the others get one from this machine
            vet(i, sys.argv[1])
        print(i, "ready", flush=True)
