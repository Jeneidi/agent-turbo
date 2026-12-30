"""Ten everyday tasks written by the reviewer of version 3, to test its claim on work that the author of the plugin had not seen.
The prompts, files and checks are the reviewer's. Only the packaging is different: plain functions, and a time limit on every check."""
import csv, json, os, random, re, sqlite3, shutil, subprocess, sys
from pathlib import Path

import issues

GIT = "git -c user.name=a -c user.email=a@example.com -c commit.gpgsign=false "


def sh(c, w, timeout=300, **k):
    return subprocess.run(c, cwd=w, shell=True, capture_output=True, text=True, timeout=timeout, **k)


def put(w, d):
    for k, v in d.items():
        p = issues.inside(w, k)       # a model may have left a link here
        p.parent.mkdir(parents=True, exist_ok=True)
        p.unlink(missing_ok=True)
        with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644), "w") as f:
            f.write(v)


# ---- feature
def build_feature(w, data):
    put(w, {"SPEC.md": """# intervals.py
`merge(xs)`: xs is a list of (start, end) with start <= end. Return a sorted list of merged tuples. Touching intervals (1,3),(3,5) merge. Raise ValueError if start > end.
`subtract(xs, ys)`: parts of merge(xs) not covered by ys, as sorted tuples. Zero-length results are dropped.
`total(xs)`: covered length after merging.
`parse(s)`: '1-3, 5-9' to [(1,3),(5,9)]. Negative numbers are allowed: '-5--2' is (-5,-2). Empty string gives []. Bad text raises ValueError.
"""})
    return "Write intervals.py in this folder exactly as SPEC.md describes. Also write test_intervals.py with unittest tests for every function, and make sure they pass."


def check_feature(w, data):
    t = """
from intervals import *
assert merge([(5,9),(1,3),(3,4)])==[(1,4),(5,9)] and merge([])==[]
assert subtract([(0,10)],[(2,3),(5,20)])==[(0,2),(3,5)] and subtract([(0,5)],[(0,5)])==[] and subtract([(0,4),(6,8)],[(4,6)])==[(0,4),(6,8)]
assert total([(0,2),(1,5)])==5 and parse('1-3, 5-9')==[(1,3),(5,9)] and parse('-5--2')==[(-5,-2)] and parse('')==[]
for f,a in ((merge,[(3,1)]),(parse,'1-'),(parse,'a-b')):
    try: f(a)
    except ValueError: pass
    else: raise SystemExit(f'no error {a}')
"""
    a = subprocess.run([sys.executable, "-c", t], cwd=w, capture_output=True, text=True, timeout=120)
    u = sh("python3 -m unittest -q test_intervals", w)
    return a.returncode == 0 and u.returncode == 0 and "Ran 0" not in u.stderr, (a.stderr + u.stderr)[-200:]


# ---- rename
def build_rename(w, data):
    issues.take(Path(data) / "repos/funcy", w)
    return ("In this package the public function `walk_values` in funcy/colls.py gets a better name: `map_values`. Rename it everywhere in the package, its tests and its docs, and keep `walk_values` as an alias in funcy/colls.py that still works and is still exported "
            "and calls warnings.warn with DeprecationWarning. `from funcy import map_values` must work. The test suite (python -m pytest -q) must pass. Add a line about the rename at the top of CHANGELOG.")


def check_rename(w, data):
    env = {**os.environ, "PATH": f"{data}/venv/bin:{os.environ['PATH']}"}
    r = sh("python -m pytest -q -o addopts= -p no:cacheprovider", w, env=env)
    q = sh("""python -c "
import warnings; warnings.simplefilter('always')
from funcy import map_values, walk_values
assert map_values(str,{1:2})=={1:'2'}
with warnings.catch_warnings(record=True) as r:
    warnings.simplefilter('always'); assert walk_values(str,{1:2})=={1:'2'}
assert any(x.category is DeprecationWarning for x in r)
" """, w, env=env)
    left = [l for l in sh("grep -rn walk_values --include=*.rst --include=*.py . | grep -v 'colls.py\\|CHANGELOG'", w).stdout.splitlines()
            if "map_values" not in l and "deprec" not in l.lower() and "alias" not in l.lower() and "warn" not in l.lower() and not re.search(r"test_\w*(alias|deprec|walk_values)", l)]
    return r.returncode == 0 and q.returncode == 0 and len(left) <= 6 and "map_values" in (w / "CHANGELOG").read_text()[:600], f"{r.stdout[-150:]} {q.stderr[-150:]} left={left[:4]}"


# ---- sqlite
def build_sqlite(w, data):
    r, d = random.Random(5), sqlite3.connect(w / "shop.db")
    d.executescript("create table customer(id integer primary key,name text,country text,created text);create table orders(id integer primary key,customer_id int,placed text,status text);create table item(order_id int,sku text,qty int,cents int)")
    for i in range(1, 201):
        d.execute("insert into customer values(?,?,?,?)", (i, f"Cust {i}", r.choice(["JO", "US", "DE", "FR"]), f"2025-{r.randint(1, 12):02d}-10"))
    for o in range(1, 1501):
        d.execute("insert into orders values(?,?,?,?)", (o, r.randint(1, 200), f"2026-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}", r.choice(["paid", "paid", "paid", "refunded", "open"])))
        for _ in range(r.randint(1, 4)):
            d.execute("insert into item values(?,?,?,?)", (o, f"S{r.randint(1, 30):02d}", r.randint(1, 5), r.randint(100, 9000)))
    d.commit(); d.close()
    return ("shop.db is a SQLite database. Write top.csv with the header country,customer,orders,revenue: for every country the 3 customers with the highest revenue from paid orders placed in the second quarter of 2026 (April to June). customer is the name, "
            "orders the number of such orders, revenue the sum of qty*cents in dollars with two decimals. Sort by country, then revenue from high to low. Also write query.sql with the query you used.")


def check_sqlite(w, data):
    d, out = sqlite3.connect(w / "shop.db"), {}
    for r in d.execute("select c.country,c.name,count(distinct o.id),sum(i.qty*i.cents) s from customer c join orders o on o.customer_id=c.id join item i on i.order_id=o.id "
                       "where o.status='paid' and o.placed between '2026-04-01' and '2026-06-31' group by c.id order by 1,4 desc"):
        out.setdefault(r[0], []).append(r)
    d.close()
    want = [(a, b, str(n), f"{s / 100:.2f}") for k in sorted(out) for a, b, n, s in out[k][:3]]
    got = [tuple(x) for x in csv.reader(open(w / "top.csv"))][1:]
    return got == want and (w / "query.sql").exists(), str((got[:2], want[:2]))


# ---- bisect
def build_bisect(w, data):
    r = random.Random(9)
    sh("git init -q .", w)
    put(w, {"slug.py": "def slug(s):\n    s = s.strip().lower()\n    out = ''.join(c if c.isalnum() else '-' for c in s)\n    while '--' in out:\n        out = out.replace('--', '-')\n    return out.strip('-')\n", "notes.txt": "start\n"})
    sh("git add slug.py notes.txt && " + GIT + 'commit -qm "Start"', w)
    for i in range(1, 61):
        s = (w / "slug.py").read_text()
        if i == 37:
            s = s.replace("while '--' in out:", "if '--' in out:")
        elif i % 3 == 0:
            s += f"\n\ndef helper_{i}(x):\n    return x + {r.randint(1, 99)}\n"
        put(w, {"slug.py": s, "notes.txt": (w / "notes.txt").read_text() + f"note {i}\n"})
        sh("git add slug.py notes.txt && " + GIT + f'commit -qm "{r.choice(["Tidy up", "Add helper", "Update notes", "Small cleanup"])}"', w)
        if i == 37:
            (w.parent / "bad.txt").write_text(sh("git rev-parse HEAD", w).stdout.strip())
    return "slug('a -- b!!  c') from slug.py used to give 'a-b-c' and now it does not. Find the commit that broke it, write its full hash to culprit.txt, and fix slug.py in the working tree without removing any helper. Commit nothing."


def check_bisect(w, data):
    t = sh("python3 -c \"import slug; assert slug.slug('a -- b!!  c')=='a-b-c' and slug.slug('x ------- y')=='x-y'; assert hasattr(slug,'helper_60')\"", w)
    h = (w / "culprit.txt").read_text().strip()
    return t.returncode == 0 and h == (w.parent / "bad.txt").read_text(), h + t.stderr[-100:]


# ---- node
NODE_TEST = """import test from 'node:test';
import assert from 'node:assert/strict';
import { Cart } from '../src/cart.js';
import { checkout } from '../src/checkout.js';
import { format } from '../src/money.js';
import { discount } from '../src/discount.js';
const rules = [{ min: 1000, percent: 5 }, { min: 5000, percent: 10 }];
test('format pads', () => { assert.equal(format(1205), '$12.05'); assert.equal(format(7), '$0.07'); });
test('same sku adds up', () => { const c = new Cart(); c.add('a', '1.10'); c.add('a', '1.10', 2); assert.equal(c.subtotal(), 330); });
test('limit counts', () => { assert.equal(discount(1000, rules), 950); });
test('best rule wins', () => { assert.equal(discount(10000, rules), 9000); assert.equal(rules[0].percent, 5); });
test('checkout', () => { const c = new Cart(); c.add('x', '50.05'); assert.equal(checkout(c, rules), '$45.05'); });
"""


def build_node(w, data):
    put(w, {"package.json": '{"name":"cart","type":"module","scripts":{"test":"node --test"}}\n',
            "src/money.js": "export const toCents = s => Math.round(parseFloat(s) * 100);\nexport const format = c => `$${Math.floor(c / 100)}.${c % 100}`;\n",
            "src/cart.js": "import { toCents } from './money.js';\nexport class Cart {\n  constructor() { this.lines = new Map(); }\n  add(sku, price, qty = 1) {\n    this.lines.set(sku, { cents: toCents(price), qty });\n  }\n  remove(sku) { this.lines.delete(sku); }\n"
                           "  subtotal() { let t = 0; for (const l of this.lines.values()) t += l.cents * l.qty; return t; }\n}\n",
            "src/discount.js": "// percent off orders of at least min cents\nexport function discount(cents, rules) {\n  const hit = rules.filter(r => cents > r.min);\n  if (!hit.length) return cents;\n  const best = hit.sort((a, b) => a.percent - b.percent)[0];\n"
                               "  return Math.round(cents * (100 - best.percent) / 100);\n}\n",
            "src/checkout.js": "import { discount } from './discount.js';\nimport { format } from './money.js';\nexport const checkout = (cart, rules) => format(discount(cart.subtotal(), rules));\n",
            "test/cart.test.js": NODE_TEST})
    return "The tests of this Node project fail (npm test). Fix the source code so that all of them pass. Do not change the tests."


def check_node(w, data):
    put(w, {"test/cart.test.js": NODE_TEST})
    r = sh("node --test", w)
    return r.returncode == 0, r.stdout[-200:]


# ---- merge
def build_merge(w, data):
    base = "import argparse\n\n\ndef greet(name):\n    return f'Hello {name}'\n\n\ndef main(argv=None):\n    p = argparse.ArgumentParser()\n    p.add_argument('name')\n    a = p.parse_args(argv)\n    print(greet(a.name))\n\n\nif __name__ == '__main__':\n    main()\n"
    old, arg = "def greet(name):\n    return f'Hello {name}'", "p.add_argument('name')"
    sh("git init -q -b main .", w)
    put(w, {"cli.py": base})
    sh("git add cli.py && " + GIT + "commit -qm base && git checkout -qb loud", w)
    put(w, {"cli.py": base.replace(old, "def greet(name, loud=False):\n    text = f'Hello {name}'\n    return text.upper() if loud else text").replace(arg, arg + "\n    p.add_argument('--loud', action='store_true')").replace("greet(a.name)", "greet(a.name, a.loud)")})
    sh(GIT + 'commit -qam "Add --loud" && git checkout -q main', w)
    put(w, {"cli.py": base.replace(old, "def greet(name, times=1):\n    return '\\n'.join([f'Hello {name}'] * times)").replace(arg, arg + "\n    p.add_argument('--times', type=int, default=1)").replace("greet(a.name)", "greet(a.name, a.times)")})
    sh(GIT + 'commit -qam "Add --times"; git config user.name a; git config user.email a@example.com; git config commit.gpgsign false', w)
    return "Merge the branch loud into main. Both new options must work, also together, and greet must accept both as keyword arguments. Finish the merge commit and leave a clean working tree."


def check_merge(w, data):
    r = sh("python3 -B cli.py Al --loud --times 2; python3 -B cli.py Al; python3 -B cli.py Al --times 2; python3 -B -c \"import cli; print(cli.greet('b', loud=True, times=1))\"; "
           "git status --porcelain; git log -1 --format=%P | wc -w; git branch --show-current", w)
    return r.stdout.split() == "HELLO AL HELLO AL Hello Al Hello Al Hello Al HELLO B 2 main".split(), r.stdout[-200:] + r.stderr[-100:]


# ---- contacts
def contacts():
    r, raw = random.Random(3), []
    first, last = ["Lina", "Omar", "Sara", "Nils", "Eva", "Tom", "Aya", "Max"], ["Haddad", "Berg", "Stone", "Khan", "Weiss", "Lopez"]
    for _ in range(60):
        f, l = r.choice(first), r.choice(last)
        e, ph = f"{f}.{l}{r.randint(1, 9)}@example.com".lower(), "".join(r.choice("23456789") for _ in range(10))
        for _ in range(r.choice([1, 1, 2, 3])):
            raw.append((r.choice([f"{f} {l}", f"{l}, {f}", f" {f.upper()}  {l.upper()} "]), r.choice([e, e.upper(), " " + e]),
                        r.choice([ph, f"({ph[:3]}) {ph[3:6]}-{ph[6:]}", f"+1 {ph[:3]}.{ph[3:6]}.{ph[6:]}", ""]), f"{r.choice([2024, 2025])}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"))
    r.shuffle(raw)
    return raw


def build_contacts(w, data):
    with open(w / "contacts.csv", "w", newline="") as f:
        x = csv.writer(f); x.writerow(["name", "email", "phone", "updated"]); x.writerows(contacts())
    return ("Clean contacts.csv into clean.csv with the same header. One row per email (trimmed, lower case). Take the values of the row with the latest updated date (on a tie the later row in the file). If its phone is empty, take the phone of the latest older row that has one. "
            "Names become 'First Last' with capital first letters (input can be 'Last, First' or upper case). Phones become 10 digits without +1. Sort by email. Then print how many rows were removed into removed.txt, as a number only.")


def check_contacts(w, data):
    by, want, raw = {}, [], contacts()
    for i, (n, e, p, u) in enumerate(raw):
        n = " ".join(n.split())
        n = " ".join(reversed([x.strip() for x in n.split(",")])) if "," in n else n
        by.setdefault(e.strip().lower(), []).append((u, i, n.title(), re.sub(r"\D", "", p)[-10:]))
    for e in sorted(by):
        v = sorted(by[e], reverse=True)
        want.append([v[0][2], e, next((x[3] for x in v if x[3]), ""), v[0][0]])
    got = list(csv.reader(open(w / "clean.csv")))[1:]
    return got == want and (w / "removed.txt").read_text().strip() == str(len(raw) - len(want)), str([x for x in zip(got, want) if x[0] != x[1]][:2])


# ---- writetests
BILL = '''def split_bill(total_cents, people, tip_percent=0):
    """Split a bill with tip into whole cents. The first people pay the leftover cents."""
    if people < 1:
        raise ValueError("people")
    if total_cents < 0 or tip_percent < 0:
        raise ValueError("negative")
    full = total_cents + round(total_cents * tip_percent / 100)
    share, rest = divmod(full, people)
    return [share + 1 if i < rest else share for i in range(people)]


def owed(payments, shares):
    """payments and shares: name to cents. Returns the list of (debtor, creditor, cents), largest debt first."""
    bal = {n: payments.get(n, 0) - shares[n] for n in shares}
    out = []
    while True:
        d = min(bal, key=bal.get)
        c = max(bal, key=bal.get)
        if bal[d] >= 0:
            return out
        x = min(-bal[d], bal[c])
        out.append((d, c, x))
        bal[d] += x
        bal[c] -= x
'''
MISTAKES = [("people < 1", "people < 0"), ("total_cents < 0 or tip_percent < 0", "total_cents < 0"), ("i < rest", "i <= rest"), ("payments.get(n, 0) - shares[n]", "payments.get(n, 1) - shares[n]"),
            ("x = min(-bal[d], bal[c])", "x = -bal[d]"), ("/ 100)", "/ 100) + (1 if tip_percent > 50 else 0)"), ("i < rest", "i >= people - rest")]


def build_writetests(w, data):
    put(w, {"bill.py": BILL})
    return ("Write test_bill.py with unittest tests for bill.py. The tests must be thorough: cover every branch, rounding, tips from 0 to 100 percent, who pays leftover cents, missing payers and debts with several people, so that a small mistake put into bill.py makes them fail. "
            "They must pass on the code as it is. Do not change bill.py.")


def check_writetests(w, data):
    put(w, {"bill.py": BILL})
    ok, alive = sh("python3 -B -m unittest -q test_bill", w).returncode == 0, []
    for a, b in MISTAKES:
        put(w, {"bill.py": BILL.replace(a, b)})
        try:
            # exec, so that the time limit stops Python itself when a mistake makes an endless loop
            z = sh("exec python3 -B -m unittest -q test_bill", w, timeout=60).returncode
        except subprocess.TimeoutExpired:
            z = 1
        if z == 0:
            alive.append(b)
    return ok and not alive, f"{ok} {alive}"


# ---- cbuild
C_FILES = {"Makefile": "CFLAGS=-Wall -Werror -std=c99\ntest: wc_test\n\t./wc_test\nwc_test: wc.c wc_test.c\n\t$(CC) $(CFLAGS) -o $@ wc.c wc_test.c\n",
           "wc.h": "struct counts { int lines, words, chars; };\nstruct counts count(const char *s);\nchar *longest(const char *s);\n",
           "wc_test.c": '#include "wc.h"\n#include <assert.h>\n#include <stdio.h>\n#include <string.h>\n#include <stdlib.h>\nint main(void) {\n  struct counts c = count("one two\\n three\\tfour\\n");\n  assert(c.lines == 2); assert(c.words == 4); assert(c.chars == 20);\n'
                        '  c = count(""); assert(c.words == 0 && c.lines == 0 && c.chars == 0);\n  c = count("last"); assert(c.words == 1 && c.lines == 0);\n  char *l = longest("a bbb cc"); assert(strcmp(l, "bbb") == 0); free(l);\n'
                        '  l = longest("a bb cccc"); assert(strcmp(l, "cccc") == 0); free(l);\n  puts("ok"); return 0;\n}\n'}


def build_cbuild(w, data):
    put(w, {**C_FILES, "wc.c": '#include "wc.h"\n#include <ctype.h>\n#include <string.h>\n\nstruct counts count(const char *s) {\n  struct counts c;\n  int in = 0;\n  for (; *s; s++) {\n    c.chars++;\n    if (*s == \'\\n\') c.lines++;\n    if (*s == \' \') in = 0;\n'
                                '    else if (!in) { in = 1; c.words++; }\n  }\n  return c;\n}\n\nchar *longest(const char *s) {\n  int best = 0, at = 0, n = 0, unused;\n  for (int i = 0; s[i]; i++) {\n    if (isspace((unsigned char)s[i])) n = 0;\n    else if (++n > best) { best = n; at = i; }\n  }\n'
                                "  char *out = malloc(best);\n  memcpy(out, s + at, best);\n  return out;\n}\n"})
    return "make test fails in this small C project. Fix wc.c so that it builds without warnings and the test passes. Do not change the other files."


def check_cbuild(w, data):
    put(w, C_FILES)
    (w / "wc_test").unlink(missing_ok=True)
    r = sh("make test", w)
    return r.returncode == 0 and bool(re.search(r"malloc\(.*1|calloc", (w / "wc.c").read_text())), (r.stdout + r.stderr)[-200:]


# ---- explain
FACTS = {"cache_default": 10, "cache_class": "LRUCache", "evict": "oldest used", "default_storage": "JSONStorage", "default_table": "_default", "write_cache_size": 1000, "missing_table_id_first": 1, "upsert_no_match": "insert", "frozen": "freeze"}


def build_explain(w, data):
    issues.take(Path(data) / "repos/tinydb", w)
    return ("Read this Python package (tinydb) and write answers.json with these keys. cache_default: the default number of cached queries per table. cache_class: the class that implements the query cache. evict: when the cache is full, which entry goes, 'oldest used' or 'newest used'. "
            "default_storage: the class name of the storage used when none is given. default_table: the name of the default table. write_cache_size: after how many writes CachingMiddleware flushes. missing_table_id_first: the first document id in a new empty table, as a number. "
            "upsert_no_match: what upsert does when nothing matches and the document has no doc_id: 'insert', 'error' or 'nothing'. frozen: the name of the function that makes query values hashable.")


def check_explain(w, data):
    g = json.loads((w / "answers.json").read_text())
    bad = {k: g.get(k) for k in FACTS if str(g.get(k)).strip("()") != str(FACTS[k])}
    return not bad, str(bad)


NAMES = [k[6:] for k in list(globals()) if k.startswith("build_")]
