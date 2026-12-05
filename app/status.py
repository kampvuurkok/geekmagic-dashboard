"""Kleine statuspagina (alleen lezen) met de details achter het schermpje.

Draait in een aparte thread op STATUS_PORT. Toont per bron de laatste waarde,
alle beschikbare updates met namen, en fouten. Ververst zichzelf elke minuut.
"""
import html
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATUS = {"bronnen": {}, "updates": None, "wordpress": None, "aws": None, "dmarc": None, "whatsapp": None, "gestart": None}
_lock = threading.Lock()


def zet(sleutel, waarde):
    with _lock:
        STATUS[sleutel] = waarde


def _e(x):
    return html.escape(str(x))


def _lijst(items, leeg="geen"):
    if not items:
        return f'<p class="ok">{_e(leeg)}</p>'
    return "<ul>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>"


def _pagina():
    with _lock:
        s = json.loads(json.dumps(STATUS, default=str))
    rijen = []
    for naam, b in sorted(s["bronnen"].items()):
        klasse = "fout" if b.get("fout") else ("oud" if b.get("stale") else "")
        waarde = b.get("waarde")
        if isinstance(waarde, dict):
            waarde = ", ".join(f"{k}: {v}" for k, v in waarde.items()
                               if k not in ("sites", "errors", "docker", "compose", "plugins", "core", "themes", "problems", "ses", "health", "domains", "tls", "failing"))
        rijen.append(
            f'<tr class="{klasse}"><td>{_e(naam)}</td><td>{_e(waarde if waarde is not None else "–")}</td>'
            f'<td>{_e(b.get("bijgewerkt") or "nog niet")}</td><td>{_e(b.get("fout") or "")}</td></tr>'
        )

    u = s.get("updates") or {}
    unraid = (
        "<h2>Unraid</h2>"
        f"<h3>Dockers</h3>{_lijst(u.get('docker'))}"
        f"<h3>Compose</h3>{_lijst(u.get('compose'))}"
        f"<h3>Plugins</h3>{_lijst(u.get('plugins'))}"
        f"<h3>Unraid zelf</h3>"
        + (f'<p class="fout">nieuwe versie: {_e(u["os"])}</p>' if u.get("os") else '<p class="ok">actueel</p>')
        + (f"<h3>Meldingen</h3>{_lijst(u.get('errors'))}" if u.get("errors") else "")
    )

    wp = s.get("wordpress") or {}
    sites = []
    for naam, info in sorted((wp.get("sites") or {}).items()):
        delen = []
        if info.get("core"):
            delen.append(f'<p class="fout">WordPress → {_e(info["core"])}</p>')
        if info.get("plugins"):
            delen.append("<p>Plugins:</p>" + _lijst(info["plugins"]))
        if info.get("themes"):
            delen.append("<p>Thema's:</p>" + _lijst(info["themes"]))
        if info.get("error"):
            delen.append(f'<p class="fout">fout: {_e(info["error"])}</p>')
        inhoud = "".join(delen) or '<p class="ok">alles actueel</p>'
        sites.append(f'<div class="site"><h3>{_e(naam)} <small>{_e(info.get("path"))}</small></h3>{inhoud}</div>')
    wordpress = "<h2>WordPress</h2>" + ("".join(sites) if sites else "<p>nog geen gegevens</p>")

    a = s.get("aws")
    if a is None:
        amazon = ""
    else:
        delen = [f"<h3>Problemen</h3>{_lijst([p[0] for p in a.get('problems') or []], 'geen problemen')}"]
        for regio, d in (a.get("ses") or {}).items():
            ids = "".join(
                f"<li>{_e(n)}: verificatie {_e(i.get('verificatie'))}, DKIM {_e(i.get('dkim'))}"
                + (f", MAIL FROM {_e(i.get('mail_from'))} {_e(i.get('mail_from_status'))}" if i.get("mail_from") else "")
                + "</li>" for n, i in d.get("identiteiten", {}).items())
            delen.append(f"<h3>SES {_e(regio)}</h3><p>verzenden: {_e(d.get('verzenden'))} · account: "
                         f"{_e(d.get('account'))} · productie: {_e(d.get('productie'))}</p><ul>{ids}</ul>")
        for arn, m in (a.get("health") or {}).items():
            delen.append(f'<div class="site"><h3>{_e(m.get("dienst"))} – {_e(m.get("code"))} '
                         f'<small>{_e(m.get("regio"))} · {_e(m.get("begin"))} · {_e(m.get("status"))}</small></h3>'
                         f'<p>{_e(m.get("omschrijving"))}</p></div>')
        if a.get("errors"):
            delen.append(f"<h3>Meldingen</h3>{_lijst(a['errors'])}")
        amazon = "<h2>Amazon (AWS)</h2>" + "".join(delen)

    dm = s.get("dmarc")
    if dm is None:
        dmarc = ""
    else:
        doms = "".join(f"<li>{_e(n)}: {_e(t['totaal'])} berichten, {_e(t['fout'])} DMARC fout</li>"
                       for n, t in sorted((dm.get("domains") or {}).items()))
        tls = "".join(f"<li>{_e(n)}: {_e(t['gelukt'])} gelukt, {_e(t['mislukt'])} mislukt</li>"
                      for n, t in sorted((dm.get("tls") or {}).items()))
        bronnen_fout = "".join(f"<li>{_e(f['domein'])} ← {_e(f['bron'])}: {_e(f['aantal'])}</li>"
                               for f in dm.get("failing") or [])
        dmarc = ("<h2>DMARC</h2>"
                 f"<p>laatste rapport: {_e(dm.get('last_report') or dm.get('note') or '–')}</p>"
                 f"<h3>Problemen</h3>{_lijst([p[0] for p in dm.get('problems') or []], 'geen problemen')}"
                 f"<h3>Per domein</h3>" + (f"<ul>{doms}</ul>" if doms else "<p>nog geen gegevens</p>")
                 + f"<h3>Afzenders die DMARC niet halen</h3>" + (f"<ul>{bronnen_fout}</ul>" if bronnen_fout else '<p class="ok">geen</p>')
                 + f"<h3>SMTP TLS</h3>" + (f"<ul>{tls}</ul>" if tls else "<p>nog geen gegevens</p>"))

    wa = s.get("whatsapp")
    if wa is None:
        whatsapp = ""
    else:
        whatsapp = ("<h2>WhatsApp naar Todoist</h2>"
                    f"<p>laatste ronde: {_e(wa.get('last_run') or '–')}"
                    + (f" · verwerkt t/m regel {_e(wa['processed'])}" if wa.get("processed") is not None else "")
                    + "</p>"
                    f"<h3>Problemen</h3>{_lijst([p[0] for p in wa.get('problems') or []], 'geen problemen')}")

    return f"""<!DOCTYPE html>
<html lang="nl"><head><meta charset="utf-8"><meta http-equiv="refresh" content="60">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GeekMagic-dashboard</title>
<style>
body{{font-family:system-ui,sans-serif;background:#1b1714;color:#f5ede4;max-width:900px;margin:2em auto;padding:0 1em}}
h1{{color:#FFD71B}} h2{{color:#FFD71B;border-bottom:1px solid #444;padding-bottom:.2em;margin-top:1.6em}}
h3{{margin:.8em 0 .2em}} small{{color:#a89a8c;font-weight:normal}}
table{{width:100%;border-collapse:collapse}} td,th{{text-align:left;padding:.35em .5em;border-bottom:1px solid #333;vertical-align:top}}
th{{color:#a89a8c;font-weight:normal}} .fout{{color:#e5533d}} .oud td{{color:#e5a03d}} .ok{{color:#7cc576}}
.site{{background:#28221d;border-radius:8px;padding:.4em 1em;margin:.6em 0}} ul{{margin:.2em 0}}
</style></head><body>
<h1>GeekMagic-dashboard</h1>
<p><small>gestart {_e(s.get("gestart") or "")} · ververst elke minuut</small></p>
<h2>Bronnen</h2>
<table><tr><th>Bron</th><th>Waarde</th><th>Bijgewerkt</th><th>Fout</th></tr>{"".join(rijen)}</table>
{unraid}
{wordpress}
{amazon}
{dmarc}
{whatsapp}
</body></html>"""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/json"):
            with _lock:
                body = json.dumps(STATUS, default=str, ensure_ascii=False, indent=1).encode()
            ctype = "application/json; charset=utf-8"
        else:
            body = _pagina().encode()
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start(poort: int):
    srv = ThreadingHTTPServer(("0.0.0.0", poort), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
