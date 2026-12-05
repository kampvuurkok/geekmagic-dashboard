"""WhatsApp-wachter: bewaakt het script dat WhatsApp-berichten naar Todoist zet.

Het script (ha-whatsapp, een User Script op Unraid) schrijft na elke ronde een klein
statusbestand in de datamap. Hier wordt alleen dat bestand gelezen: is de laatste
ronde te lang geleden, of meldde het script een fout, dan is dat een probleem.
"""
import datetime as dt
import json


def fetch_whatsapp(cfg: dict) -> dict:
    res = {"last_run": None, "processed": None, "problems": [], "total": 0, "urgent": False}
    problemen = []
    try:
        with open(cfg["file"], encoding="utf-8") as f:
            s = json.load(f)
    except FileNotFoundError:
        s = None
        problemen.append(("nog geen status van het script", False))
    except (OSError, ValueError) as e:
        s = None
        problemen.append((f"status onleesbaar: {type(e).__name__}", False))

    if isinstance(s, dict):
        res["processed"] = s.get("regel")
        try:
            laatste = dt.datetime.fromtimestamp(int(s.get("run")), dt.timezone.utc)
        except (TypeError, ValueError, OverflowError, OSError):
            laatste = None
        if laatste is None:
            problemen.append(("status zonder tijdstip", False))
        else:
            res["last_run"] = laatste.astimezone().strftime("%d-%m %H:%M")
            oud = dt.datetime.now(dt.timezone.utc) - laatste
            if oud > dt.timedelta(seconds=cfg["stale"]):
                vorm = "%H:%M" if oud < dt.timedelta(hours=20) else "%d-%m %H:%M"
                problemen.append((f"script staat stil sinds {laatste.astimezone().strftime(vorm)}", True))
        fout = str(s.get("fout") or "").strip()
        if fout:
            problemen.append((fout[:80], True))
    elif s is not None:
        problemen.append(("status heeft een onbekende vorm", False))

    res["problems"] = problemen
    res["total"] = len(problemen)
    res["urgent"] = any(e for _, e in problemen)
    return res
