"""pytest plugin behind turbo-test: records which project functions each test runs and ranks them by how closely they follow the failures.

Score (Ochiai, the usual choice in spectrum-based fault localization): failing tests that ran the function,
divided by sqrt(all failing tests * all tests that ran the function).
"""
import ast, inspect, math, os, re, sys, textwrap
import pytest

RAN, FAILED, ERRORS, RAISED = {}, set(), {}, {}
FUNCS, LINES, CHARS, SHOWN = 6, 40, 8000, 8


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    codes = set()
    before = sys.getprofile()
    sys.setprofile(lambda frame, event, arg: codes.add(frame.f_code) if event == "call" else None)
    try:
        yield
    finally:
        sys.setprofile(before)
        RAN[item.nodeid] = codes


def ours(code, root):
    """Project code that is not a test, and not a repr that pytest itself calls to explain a failure."""
    f = code.co_filename
    rel = os.path.relpath(f, root)
    return (os.path.isabs(f) and not rel.startswith("..") and "site-packages" not in f and code.co_name[:1] != "<" and code.co_name != "__repr__"
            and not re.search(r"(^|/)(tests?/|test_|conftest)|_test\.py$|/\.?venv/", rel))


def pytest_runtest_makereport(item, call):
    tb, last = call.excinfo.tb if call.excinfo else None, None
    while tb:
        if ours(tb.tb_frame.f_code, str(item.config.rootpath)):
            last = tb.tb_frame.f_code, tb.tb_lineno
        tb = tb.tb_next
    if last:
        RAISED[item.nodeid] = last


def pytest_runtest_logreport(report):
    if not report.failed:
        return
    FAILED.add(report.nodeid)
    text = str(report.longrepr)
    keep = [l for l in text.splitlines() if re.match(r"(>|E )", l)] or text.splitlines()[-3:]
    ERRORS.setdefault((report.nodeid.split("[")[0], "\n".join(l[:200] for l in keep[-7:])), []).append(report.nodeid)


def rank(root):
    fails = {t: RAN.get(t, set()) for t in FAILED}
    count, bad = {}, {}
    for t, codes in RAN.items():
        for c in codes:
            count[c] = count.get(c, 0) + 1
            if t in FAILED:
                bad[c] = bad.get(c, 0) + 1

    score = {c: n / math.sqrt(len(FAILED) * count[c]) for c, n in bad.items() if ours(c, root)}
    order = sorted(score, key=lambda c: (-score[c], c.co_filename, c.co_firstlineno))
    # First the functions that raised. Then, as two bugs often fail different tests, the best function for the tests still unexplained.
    where = {t: c for t, (c, _) in RAISED.items()}
    raised = [where[t] for t in FAILED if where.get(t) in score]
    picked = sorted(set(raised), key=lambda c: (-raised.count(c), order.index(c)))[:FUNCS // 2]
    left = {t for t in fails if where.get(t) not in picked}
    while left and len(picked) < FUNCS:
        local = {c: sum(c in fails[t] for t in left) / math.sqrt(len(left) * count[c]) for c in order if c not in picked}
        best = max(local, key=local.get, default=None)
        if not best or not local[best]:
            break
        picked.append(best)
        left -= {t for t in left if best in fails[t]}
    out = []
    for c in picked + order:          # a nested function is already printed inside the one around it
        if c not in out and not any(o.co_filename == c.co_filename and o.co_firstlineno < c.co_firstlineno <= max(l for *_, l in o.co_lines() if l) for o in out):
            out.append(c)
    return out[:FUNCS], score


def source(code, marks):
    """Numbered lines of a function without its docstring, cut to a window around the line that raised."""
    src, first = inspect.getsourcelines(code)
    skip = set()
    try:
        fn = ast.parse(textwrap.dedent("".join(src))).body[0]
        if ast.get_docstring(fn) and len(fn.body) > 1:
            skip = set(range(fn.body[0].lineno - 1, fn.body[0].end_lineno))
    except (SyntaxError, IndexError, TypeError):
        pass
    rows = [("RAISED HERE " if first + i in marks else "") + f"{first + i:5} {l.rstrip()}" for i, l in enumerate(src) if i not in skip and l.strip()]
    hit = next((k for k, r in enumerate(rows) if r.startswith("RAISED")), 0)
    start = max(0, min(hit - LINES // 2, len(rows) - LINES))
    out = rows[start:start + LINES]
    if start:
        out.insert(0, f"      ... {start} lines above")
    if start + LINES < len(rows):
        out.append(f"      ... {len(rows) - start - LINES} lines below")
    return out, first


def pytest_terminal_summary(terminalreporter, config):
    if not FAILED:
        return
    w = terminalreporter.write_line
    root = str(config.rootpath)
    w("")
    codes, score = rank(root)
    used = 0
    marks = {(c.co_filename, n) for c, n in RAISED.values()}
    if codes:
        w("\nFunctions most linked to the failures (a ranking from which tests ran what, not a verdict; a check that raised can itself be the wrong line):")
    for c in codes:
        try:
            rows, first = source(c, {n for f, n in marks if f == c.co_filename})
        except (OSError, TypeError):
            continue
        body = "\n".join(rows)
        if used and used + len(body) > CHARS:
            w(f"--- {os.path.relpath(c.co_filename, root)}:{first} {c.co_name} (score {score[c]:.2f}, source left out to stay short)")
            continue
        used += len(body)
        w(f"--- {os.path.relpath(c.co_filename, root)}:{first} {c.co_name} (score {score[c]:.2f})\n{body}")
    w("")
    kinds = {}
    for (test, err), ids in ERRORS.items():
        kinds.setdefault(test, []).append((err, ids))
    for test, errs in list(kinds.items())[:SHOWN]:
        n = sum(len(ids) for _, ids in errs)
        w(f"FAILED {test}" + (f" ({n} failing cases, the first {min(2, len(errs))} kinds are shown)" if n > 1 else ""))
        for err, ids in errs[:2]:
            at = RAISED.get(ids[0])
            w((f"{ids[0][len(test):]}\n" if ids[0] != test else "") + err + (f"\n    raised in {at[0].co_name}, {os.path.relpath(at[0].co_filename, root)}:{at[1]}" if at else ""))
    if len(kinds) > SHOWN:
        w(f"... and {len(kinds) - SHOWN} more failing tests: " + ", ".join(list(kinds)[SHOWN:SHOWN + 12]))
