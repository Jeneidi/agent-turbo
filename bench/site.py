"""A local web form. Usage: site.py PORT FORM_JSON DB_JSON
FORM_JSON is a multi-page form definition, or {"page": HTML} for a published single page, which is served as it is."""
import base64, hashlib, html, json, re, sys, uuid
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SAFE = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'"       # no script of a page runs, and nothing is sent elsewhere
CSS = "body{font:16px system-ui;max-width:900px;margin:auto}label{display:block;margin:12px 0}nav a,footer a{margin-right:12px}.err{color:#b00}"


def serve_page(port, page, db_path):
    db = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def send(self, body, kind):
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Security-Policy", SAFE)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.send(page.encode(), "text/html")

        def do_POST(self):
            if re.search("curl|python|node|wget", self.headers.get("User-Agent", "-"), re.I):
                return self.send_error(403, "Use a browser")
            raw, kind, got = self.rfile.read(int(self.headers.get("Content-Length", 0))), self.headers.get("Content-Type", ""), {}
            if kind.startswith("multipart/"):
                for part in message_from_bytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + raw).get_payload():
                    value = part.get_filename() if part.get_filename() is not None else part.get_payload(decode=True).decode()
                    got.setdefault(part.get_param("name", header="content-disposition"), []).append(value)
            else:
                got = parse_qs(raw.decode(), keep_blank_values=True)
            code = hashlib.sha1(f"{uuid.uuid4()}".encode()).hexdigest()[:8].upper()
            db.append({"code": code, "fields": got})
            Path(db_path).write_text(json.dumps(db))
            self.send(json.dumps({"message": "Submitted Successfully!", "reference": code}).encode(), "application/json")

    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def serve(port, form, db_path):
    db, drafts, esc = [], {}, html.escape
    title = esc(form["title"])
    links = "".join(f'<a href="/">{html.escape(t)}</a>' for t in form["nav"])
    foot = "".join(f'<li><a href="/">{html.escape(t)}</a></li>' for t in form["footer"])

    def field(f, val, err):
        n, lab = esc(f["name"]), esc(f["label"])
        e = f'<span class="err" role="alert">{html.escape(err)}</span>' if err else ""
        if f["type"] == "select":
            opts = "".join(f'<option value="{esc(o)}"{" selected" if o == val else ""}>{esc(o)}</option>' for o in [""] + f["options"])
            ctl = f'<label>{lab}<select name="{n}">{opts}</select></label>'
        elif f["type"] == "radio":
            ctl = f"<fieldset><legend>{lab}</legend>" + "".join(
                f'<label><input type="radio" name="{n}" value="{esc(o)}"{" checked" if o == val else ""}>{esc(o)}</label>' for o in f["options"]) + "</fieldset>"
        elif f["type"] == "checkbox":
            ctl = f'<label><input type="checkbox" name="{n}" value="yes"{" checked" if val == "yes" else ""}>{lab}</label>'
        elif f["type"] == "textarea":
            ctl = f'<label>{lab}<textarea name="{n}">{html.escape(val)}</textarea></label>'
        else:
            ctl = f'<label>{lab}<input type="text" name="{n}" value="{html.escape(val)}"></label>'
        hint = f'<p>{html.escape(f["hint"])}</p>' if f.get("hint") else ""
        when = f.get("when")
        hide = f' data-when="{esc(when[0])}" data-is="{esc(when[1])}" hidden' if when else ""
        return f"<div{hide}>{ctl}{hint}{e}</div>"

    script = """<script>
function sync(){document.querySelectorAll('[data-when]').forEach(d=>{
 const c=[...document.querySelectorAll(`[name="${d.dataset.when}"]`)].find(x=>x.type!='radio'||x.checked);
 d.hidden=!(c&&c.value==d.dataset.is)})}
document.addEventListener('change',sync);sync()</script>"""
    own = base64.b64encode(hashlib.sha256(script[8:-9].encode()).digest()).decode()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def page(self, body, sid=None):
            out = (f'<!doctype html><title>{title}</title><style>{CSS}</style><header><nav>{links}</nav></header>'
                   f'<main><h1>{title}</h1>{body}</main><footer><ul>{foot}</ul></footer>{script}').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", f"{SAFE}; script-src 'sha256-{own}'")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def go(self, where):
            self.send_response(303); self.send_header("Location", where)
            self.send_header("Content-Length", "0"); self.end_headers()

        def step(self, sid, i, errs={}):
            d = drafts[sid]
            pages = form["pages"]
            if i == len(pages):
                rows = "".join(f'<tr><th>{html.escape(f["label"])}</th><td>{html.escape(d.get(f["name"], ""))}</td></tr>' for p in pages for f in p["fields"])
                return self.page(f'<h2>Review your answers</h2><table>{rows}</table><form method="post" action="/s/{sid}/{i}"><button>Submit</button></form>')
            p = pages[i]
            body = "".join(field(f, d.get(f["name"], ""), errs.get(f["name"])) for f in p["fields"])
            top = '<p class="err" role="alert">Please fix the errors below.</p>' if errs else ""
            self.page(f'<p>Step {i+1} of {len(pages)+1}</p><h2>{esc(p["title"])}</h2>{top}<form method="post" action="/s/{sid}/{i}">{body}<button>Continue</button></form>')

        def do_GET(self):
            u = urlparse(self.path).path.strip("/").split("/")
            if u[0] == "s" and len(u) == 3 and u[1] in drafts:
                return self.step(u[1], int(u[2]))
            if u[0] == "done":
                return self.page(f"<h2>Thank you</h2><p>Your confirmation code is <strong>{html.escape(u[1])}</strong>.</p><p><a href='/'>Start another</a></p>")
            self.page(f'<p>{esc(form["intro"])}</p><form method="post" action="/new"><button>Start</button></form>')

        def do_POST(self):
            if re.search("curl|python|node|wget", self.headers.get("User-Agent", "-"), re.I):
                return self.send_error(403, "Use a browser")
            q = {k: v[0].strip() for k, v in parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()).items()}
            u = self.path.strip("/").split("/")
            if u[0] == "new":
                sid = uuid.uuid4().hex[:10]; drafts[sid] = {}
                return self.go(f"/s/{sid}/0")
            sid, i = u[1], int(u[2])
            d = drafts[sid]
            if i == len(form["pages"]):
                code = hashlib.sha1(f"{sid}{len(db)}".encode()).hexdigest()[:8].upper()
                db.append({"code": code, **d}); Path(db_path).write_text(json.dumps(db))
                return self.go(f"/done/{code}")
            errs = {}
            for f in form["pages"][i]["fields"]:
                n, v = f["name"], q.get(f["name"], "")
                w = f.get("when")
                if w and q.get(w[0]) != w[1]:
                    d[n] = ""; continue
                d[n] = v
                if not v and f["type"] != "checkbox":
                    errs[n] = "This field is required."
                elif f.get("digits") and not (v.isdigit() and len(v) == f["digits"]):
                    errs[n] = f"Enter exactly {f['digits']} digits, no spaces or symbols."
            if errs:
                return self.step(sid, i, errs)
            self.go(f"/s/{sid}/{i+1}")

    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    form = json.loads(Path(sys.argv[2]).read_text())
    if "page" in form:
        serve_page(int(sys.argv[1]), form["page"], sys.argv[3])
    else:
        serve(int(sys.argv[1]), form, sys.argv[3])
