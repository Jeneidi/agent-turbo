"""pytest plugin behind turbo-test: records which project lines each test runs and ranks them by how closely they follow the failures.

Score (Ochiai, the usual choice in spectrum-based fault localization): failing tests that ran the line,
divided by sqrt(all failing tests * all tests that ran the line). A function has the score of its best line.
Lines need Python 3.12 (sys.monitoring, which reports a line once per test and costs little). Older versions rank whole functions.
"""
import ast, inspect, math, os, re, sys, textwrap
import pytest

RAN, FAILED, ERRORS, RAISED = {}, set(), {}, {}          # RAN: test -> {(code, line or None)}
FUNCS, LINES, CHARS, SHOWN = 6, 44, 9000, 8
MON = getattr(sys, "monitoring", None)
NOW, MINE, ROOT = set(), {}, ["."]


def on_line(code, line):
    if code not in MINE:
        MINE[code] = ours(code, ROOT[0])
    if MINE[code]:
        NOW.add((code, line))
        NOW.add((code, None))
    return MON.DISABLE                                    # once per test is enough


def pytest_configure(config):
    global MON
    ROOT[0] = str(config.rootpath)
    if MON:
        try:
            MON.use_tool_id(4, "turbo-test")
            MON.register_callback(4, MON.events.LINE, on_line)
        except ValueError:                                # another tool has the slot
            MON = None


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    NOW.clear()
    before = sys.getprofile()
    if MON:
        MON.restart_events()
        MON.set_events(4, MON.events.LINE)
    else:
        sys.setprofile(lambda frame, event, arg: NOW.add((frame.f_code, None)) if event == "call" and ours(frame.f_code, ROOT[0]) else None)
    try:
        yield
    finally:
        if MON:
            MON.set_events(4, 0)
        else:
            sys.setprofile(before)
        RAN[item.nodeid] = set(NOW)


def ours(code, root):
    """Project code that is not a test, and not a repr that pytest itself calls to explain a failure."""
    f = os.path.realpath(code.co_filename)               # a link counts as the file it leads to
    rel = os.path.relpath(f, os.path.realpath(root))
    return (os.path.isabs(code.co_filename) and not rel.startswith("..") and "site-packages" not in f and code.co_name[:1] != "<" and code.co_name != "__repr__"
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


def best(tests, count):
    """Per function: its best score for these failing tests, and the lines that have it when they say more than the whole function."""
    bad, out = {}, {}
    for t in tests:
        for x in RAN.get(t, ()):
            bad[x] = bad.get(x, 0) + 1
    score = {x: n / math.sqrt(len(tests) * count[x]) for x, n in bad.items()}
    for (c, line), v in score.items():
        old = out.get(c, (0, []))
        out[c] = (v, [line]) if v > old[0] + 1e-9 else (old[0], old[1] + [line]) if v > old[0] - 1e-9 else old
    return {c: (v, sorted(filter(None, ls)) if None not in ls else []) for c, (v, ls) in out.items()}


def rank():
    count = {}
    for xs in RAN.values():
        for x in xs:
            count[x] = count.get(x, 0) + 1
    whole = best(FAILED, count)
    order = sorted(whole, key=lambda c: (-whole[c][0], c.co_filename, c.co_firstlineno))
    focus = {c: set(ls) for c, (_, ls) in whole.items()}
    # First the functions that raised. Then, as two bugs often fail different tests, the best function for the tests still unexplained.
    where = {t: c for t, (c, _) in RAISED.items()}
    raised = [where[t] for t in FAILED if where.get(t) in whole]
    picked = sorted(set(raised), key=lambda c: (-raised.count(c), order.index(c)))[:FUNCS // 2]
    left = {t for t in FAILED if where.get(t) not in picked}
    while left and len(picked) < FUNCS:
        local = {c: v for c, v in best(left, count).items() if c not in picked}
        top = max(local, key=lambda c: (local[c][0], -order.index(c)), default=None)
        if not top:
            break
        picked.append(top)
        focus[top] |= set(local[top][1])
        left -= {t for t in left if any((top, l) in RAN[t] for l in local[top][1] or [None])}
    out = []
    for c in picked + order:          # a nested function is already printed inside the one around it
        if c not in out and not any(o.co_filename == c.co_filename and o.co_firstlineno < c.co_firstlineno <= max(l for *_, l in o.co_lines() if l) for o in out):
            out.append(c)
    return out[:FUNCS], {c: v for c, (v, _) in whole.items()}, focus


def source(code, marks, focus):
    """Numbered lines of a function without its docstring. A long one is cut to the parts around the lines that raised or follow the failures."""
    src, first = inspect.getsourcelines(code)
    skip = set()
    try:
        fn = ast.parse(textwrap.dedent("".join(src))).body[0]
        if ast.get_docstring(fn) and len(fn.body) > 1:
            skip = set(range(fn.body[0].lineno - 1, fn.body[0].end_lineno))
    except (SyntaxError, IndexError, TypeError):
        pass
    rows = [(first + i, l.rstrip()) for i, l in enumerate(src) if i not in skip and l.strip()]
    at = [k for k, (n, _) in enumerate(rows) if n in marks] + [k for k, (n, _) in enumerate(rows) if n in focus]
    keep = set(range(len(rows))) if len(rows) <= LINES else set()
    for reach in range(LINES):                             # grow around the marked lines, the most telling ones first
        for k in at or [0]:
            keep |= {x for x in (k - reach, k + reach // 2) if 0 <= x < len(rows) and len(keep) < LINES}
    out, last = [], -1
    for k in sorted(keep):
        if k > last + 1:
            out.append(f"      ... {k - last - 1} lines")
        n, l = rows[k]
        out.append(("RAISED HERE " if n in marks else "") + f"{n:5}{'*' if n in focus else ' '}{l}")
        last = k
    if last < len(rows) - 1:
        out.append(f"      ... {len(rows) - last - 1} lines")
    return out, first


def pytest_terminal_summary(terminalreporter, config):
    if not FAILED:
        return
    # source and messages are other people's text: show control characters, do not send them to the terminal
    w = lambda s: terminalreporter.write_line("".join(c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1] for c in s))
    root = str(config.rootpath)
    w("")
    codes, score, focus = rank()
    used = 0
    marks = {(c.co_filename, n) for c, n in RAISED.values()}
    if codes:
        w("\nFunctions most linked to the failures (a ranking from which tests ran what, not a verdict). * marks the lines that follow the failures most closely. "
          "The wrong line is often one of them, the condition just above them, or a check that raised:")
    for c in codes:
        try:
            rows, first = source(c, {n for f, n in marks if f == c.co_filename}, focus[c])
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
