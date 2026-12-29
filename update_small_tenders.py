"""
Update small tenders for the French tender finder.

Downloads the public RSS feeds of French buyer platforms (built on the Atexo software) and saves
the open tenders to small_tenders_data.js, next to french_tender_finder.html.

These platforms list many small tenders (MAPA, under about 90,000 EUR) that never appear in BOAMP.
Their feeds can't be read directly by a web page, which is why this script exists.
The state platform PLACE (marches-publics.gouv.fr) is loaded live by the page itself, so it is not included here.

Run it by double-clicking "Update small tenders.bat", or:  python update_small_tenders.py
Needs only Python 3 (no extra packages).
"""
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

PLATFORMS = {
    "marches.megalis.bretagne.bzh": "Mégalis Bretagne",
    "marches.maximilien.fr": "Maximilien (Île-de-France)",
    "demat-ampa.fr": "AMPA (Nouvelle-Aquitaine)",
    "marchespublics596280.fr": "Nord & Pas-de-Calais",
    "marches.ternum-bfc.fr": "Territoires Numériques BFC",
    "plateforme.alsacemarchespublics.eu": "Alsace Marchés Publics",
    "marchespublics.nantesmetropole.fr": "Nantes Métropole",
    "marchespublics.eure.fr": "Eure",
    "marches.local-trust.com": "Local Trust",
    "marchespublics.ampmetropole.fr": "Aix-Marseille-Provence Métropole",
    "mpe.mairie-marseille.fr": "Ville de Marseille",
    "marchespublics.paysdelaloire.fr": "Région Pays de la Loire",
    "webmarche.solaere.recia.fr": "Solaere (Centre-Val de Loire)",
    "marches.departement13.fr": "Bouches-du-Rhône",
    "www.eguadeloupe.com": "Guadeloupe",
    "marches.montpellier3m.fr": "Montpellier Méditerranée Métropole",
    "webmarche.adullact.org": "Adullact",
    "marches.departement86.fr": "Vienne",
    "marches-publics.inrap.fr": "Inrap",
    "profilacheteur.meuse.fr": "Meuse",
}

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "small_tenders_data.js")


def iso(value):
    try:
        return parsedate_to_datetime(value).isoformat()
    except Exception:
        return ""


def fetch(host):
    req = urllib.request.Request(f"https://{host}/rssOnline.xml", headers={"User-Agent": "Mozilla/5.0 (tender finder)"})
    with urllib.request.urlopen(req, timeout=90) as res:
        return res.read()


def parse(host, data):
    now = datetime.now(timezone.utc)
    items = []
    for it in ET.fromstring(data).iter("item"):
        cats = {}
        for c in it.findall("category"):
            cats.setdefault(c.get("domain"), []).append((c.text or "").strip())
        one = lambda k: (cats.get(k) or [""])[0]
        if one("Avis") != "AAPC":  # keep calls for tenders only (skip award and information notices)
            continue
        deadline = iso(one("DateLimite") or one("ClosureDate"))
        if not deadline or datetime.fromisoformat(deadline) <= now:
            continue
        deps = [d.strip() for d in one("LieuxExecution").split(",") if d.strip()]
        items.append({
            "src": host,
            "url": (it.findtext("link") or "").strip(),
            "title": one("Titre") or (it.findtext("title") or "").strip(),
            "desc": one("Objet") or (it.findtext("description") or "").strip(),
            "buyer": one("Organisme_nom"),
            "entity": one("EntiteAchat"),
            "proc": one("Procedure"),
            "deadline": deadline,
            "published": iso(one("DateOuverture") or it.findtext("pubDate") or ""),
            "cat": one("Category"),
            "deps": deps,
            "pc": one("Organisme_code_postal"),
            "cpv": [c for c in cats.get("cpv", []) if c],
            "lots": [l for l in cats.get("Lot", []) if l],
        })
    return items


def main():
    print("Downloading tenders from", len(PLATFORMS), "buyer platforms...\n")
    results, counts, failed = [], {}, []

    def work(host):
        try:
            return host, parse(host, fetch(host)), None
        except Exception as e:  # one platform failing must not stop the others
            return host, [], e

    with ThreadPoolExecutor(max_workers=6) as pool:
        for host, items, err in pool.map(work, PLATFORMS):
            if err:
                failed.append(host)
                print(f"  ✗ {PLATFORMS[host]:38} could not be read ({err})")
            else:
                results += items
                counts[host] = len(items)
                small = sum(1 for i in items if i["proc"] == "MAPA")
                print(f"  ✓ {PLATFORMS[host]:38} {len(items):5} open tenders ({small} small / MAPA)")

    payload = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "platforms": {h: {"name": PLATFORMS[h], "count": counts.get(h, 0), "ok": h not in failed} for h in PLATFORMS},
        "items": results,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("window.SMALL_TENDERS=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n")

    print(f"\nSaved {len(results)} open tenders to {OUT}")
    if failed:
        print(f"{len(failed)} platform(s) could not be reached this time; run again later to retry them.")
    print("Reload french_tender_finder.html in your browser to see them.")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
