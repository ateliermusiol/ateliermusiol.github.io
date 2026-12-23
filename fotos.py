"""Verkleinert die Fotos aus "originale" für die Website.

Die Originale werden nur gelesen. Neue Bilder landen in docs/bilder,
Titel und Texte kommen aus texte.ini.
"""
import base64
import configparser
import hashlib
import html
import io
import json
import urllib.parse
import re
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageOps, ImageChops

BASIS = Path(__file__).resolve().parent
ORIGINALE = BASIS / "originale"
DOCS = BASIS / "docs"
BILDER = DOCS / "bilder"
TEXTE = BASIS / "texte.ini"
UMBENENNUNG = BASIS / "umbenennung.txt"  # alte Dateinamen der Originale, bleibt nur auf dem PC
THEMEN_TEXTE = BASIS / "themen.ini"  # Einleitungen für die Sammelseiten
VORSCHAU = DOCS / "vorschau.jpg"  # Bild für Link-Vorschauen (WhatsApp, Facebook …)
VORSCHAU_TITEL = "Herbstfeuer"     # dieses Foto erscheint, wenn jemand den Link teilt
# Logo (A-M-Monogramm) für Browser-Tab, Google und Handy-Startbildschirm
LOGOS = {DOCS / n for n in ("favicon-96.png", "logo-192.png", "logo-512.png", "apple-touch-icon.png")}
SEITEN = DOCS / "foto"            # eine eigene Seite je Foto (für Google)
ADRESSE = "https://atelier-musiol.de"
URHEBER = "Atelier Musiol"

ENDUNGEN = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
GROSS = (2400, 100)  # längste Seite in Pixeln, WebP-Qualität (100 = höchste Stufe)
KLEIN = (1000, 100)
# AVIF: gleiche Qualität bei rund einem Drittel weniger Daten, Farbe in voller Auflösung.
# Browser, die AVIF können (fast alle), bekommen diese Dateien; die WebP-Dateien bleiben als Ersatz.
GROSS_AVIF = (2400, 90)
KLEIN_AVIF = (1000, 90)
# Zwischengrößen (längste Seite): jedes Gerät lädt die kleinste Fassung, die für seinen
# Bildschirm noch voll scharf ist. Gleiche Qualität wie oben, nur weniger Pixel.
ZWISCHEN = (1200, 1600, 2000)
ZWISCHEN_QUALITAET = 94  # etwas höher: kleinere Fassungen tragen mehr Details je Pixel
GRENZE_MB = 1000
# Reihenfolge wie im Menü der Website
KATEGORIEN = ["Porträt", "Natur", "Experimentelles"]


def aufnahmedatum(bild, pfad):
    datum = bild.getexif().get_ifd(0x8769).get(36867)
    if datum and str(datum)[:4].isdigit() and str(datum)[:4] != "0000":
        return str(datum)
    return datetime.fromtimestamp(pfad.stat().st_mtime).strftime("%Y:%m:%d %H:%M:%S")


def aufbereiten(bild):
    """Richtig drehen, in sRGB umrechnen und alle Metadaten (auch GPS) weglassen.
    (Beim Speichern kommt nur die Urheber-Angabe dazu, siehe URHEBER_XMP.)"""
    profil = bild.info.get("icc_profile")
    bild = ImageOps.exif_transpose(bild)
    if profil:
        try:
            bild = ImageCms.profileToProfile(
                bild, ImageCms.ImageCmsProfile(io.BytesIO(profil)),
                ImageCms.createProfile("sRGB"), outputMode="RGB")
        except ImageCms.PyCMSError:
            pass
    bild = bild.convert("RGB")
    sauber = Image.new("RGB", bild.size)
    sauber.paste(bild)
    return sauber


def zahlen(angabe, feld):
    """Liest Prozentwerte wie "0 11 89 100"."""
    werte = [float(w.replace(",", ".")) for w in angabe.split()]
    if not all(0 <= w <= 100 for w in werte):
        raise ValueError(f"{feld}: nur Werte von 0 bis 100 erlaubt")
    return werte


def abdecken(bild, angabe):
    """Füllt ein Vieleck (z. B. ein Kennzeichen) mit dessen hellem Grundton."""
    werte = zahlen(angabe, "abdecken")
    if len(werte) < 6 or len(werte) % 2:
        raise ValueError("abdecken: mindestens drei Punkte (x y) nötig")
    b, h = bild.size
    ecken = [(x * b / 100, y * h / 100) for x, y in zip(werte[::2], werte[1::2])]
    maske = Image.new("L", bild.size)
    ImageDraw.Draw(maske).polygon(ecken, fill=255)
    ton = []
    for kanal in bild.split():
        histogramm, summe = kanal.histogram(maske), 0
        ziel = 0.6 * sum(histogramm)
        for wert, anzahl in enumerate(histogramm):
            summe += anzahl
            if summe >= ziel:
                ton.append(wert)
                break
    bild.paste(tuple(ton), mask=maske.filter(ImageFilter.GaussianBlur(b / 2400)))


def zuschneiden(bild, angabe):
    werte = zahlen(angabe, "ausschnitt")
    if len(werte) != 4 or werte[0] >= werte[2] or werte[1] >= werte[3]:
        raise ValueError("ausschnitt: vier Werte nötig (links oben rechts unten)")
    b, h = bild.size
    links, oben, rechts, unten = werte
    return bild.crop((round(links * b / 100), round(oben * h / 100),
                      round(rechts * b / 100), round(unten * h / 100)))


# Einzige Angabe, die in die Bilddateien geschrieben wird: wer das Foto gemacht hat.
# Google Bilder zeigt sie als Urheber an. Kein Ort, kein Datum, keine Kameradaten.
URHEBER_XMP = (
    '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
    '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/"'
    ' xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/">'
    f'<dc:creator><rdf:Seq><rdf:li>{URHEBER}</rdf:li></rdf:Seq></dc:creator>'
    f'<dc:rights><rdf:Alt><rdf:li xml:lang="x-default">© {URHEBER}</rdf:li></rdf:Alt></dc:rights>'
    f'<photoshop:Credit>{URHEBER}</photoshop:Credit>'
    '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>').encode("utf-8")


def kurzname(text):
    """"Herbstfeuer · Bagno, Steinfurt" -> "herbstfeuer-bagno-steinfurt" (für Datei- und Seitennamen)."""
    text = text.lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("é", "e"), ("è", "e")):
        text = text.replace(alt, neu)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:70].strip("-")


def ist_schwarzweiss(bild):
    """True, wenn in dem Foto keine Farbe steckt (Rot = Grün = Blau überall)."""
    probe = bild.copy()
    probe.thumbnail((800, 800))
    r, g, b = probe.convert("RGB").split()
    return max(ImageChops.difference(r, g).getextrema()[1], ImageChops.difference(r, b).getextrema()[1]) <= 2


def speichern(bild, ziel, vorgabe):
    seite, qualitaet = vorgabe
    kopie = bild.copy()
    kopie.thumbnail((seite, seite), Image.Resampling.LANCZOS)
    vorlaeufig = ziel.with_suffix(".tmp")
    if ziel.suffix == ".avif":
        kopie.save(vorlaeufig, "AVIF", quality=qualitaet, subsampling="4:4:4", speed=4, xmp=URHEBER_XMP)
    elif ist_schwarzweiss(kopie):
        # Schwarz-Weiß verlustfrei: sonst entstehen in den dunklen Stellen sichtbare Kästchen.
        kopie.save(vorlaeufig, "WEBP", lossless=True, quality=100, method=6, xmp=URHEBER_XMP)
    else:
        kopie.save(vorlaeufig, "WEBP", quality=qualitaet, method=6, xmp=URHEBER_XMP)
    vorlaeufig.replace(ziel)


def kennung_von(pfad, flaeche="", ausschnitt=""):
    # Feste Angabe, damit die Dateinamen gleich bleiben, wenn sich nur die Qualität ändert.
    einstellung = repr(((2400, 84), (1000, 78), "urheber-1")) + (repr((flaeche, ausschnitt)) if flaeche or ausschnitt else "")
    return hashlib.sha256(pfad.read_bytes() + einstellung.encode()).hexdigest()[:12]


def verarbeiten(pfad, name, flaeche="", ausschnitt=""):
    """name: sprechender Dateiname, z. B. "herbstfeuer-bagno-steinfurt-1a2b3c4d5e6f".
    Ändert sich nur der Titel, wird die vorhandene Datei bloß umbenannt."""
    kennung = kennung_von(pfad, flaeche, ausschnitt)
    gross = BILDER / f"{name}-gross.webp"
    klein = BILDER / f"{name}-klein.webp"
    gross_avif = BILDER / f"{name}-gross.avif"
    klein_avif = BILDER / f"{name}-klein.avif"
    zwischen_avif = {s: BILDER / f"{name}-{s}.avif" for s in ZWISCHEN}
    zwischen_webp = {s: BILDER / f"{name}-{s}.webp" for s in ZWISCHEN}
    for ziel in (gross, klein, gross_avif, klein_avif, *zwischen_avif.values(), *zwischen_webp.values()):
        if not ziel.exists():
            vorhanden = sorted(BILDER.glob(f"*{kennung}-{ziel.name.rsplit('-', 1)[1]}"))
            if vorhanden:
                vorhanden[0].replace(ziel)

    def ziele_fuer(schwarzweiss, laenge):
        ziele = [(gross, GROSS), (klein, KLEIN)]
        stufen = [s for s in ZWISCHEN if laenge is None or s < laenge]
        if schwarzweiss:  # Schwarz-Weiß: verlustfreies WebP (speichern() erkennt das selbst)
            ziele += [(zwischen_webp[s], (s, 100)) for s in stufen]
        else:
            ziele += [(gross_avif, GROSS_AVIF), (klein_avif, KLEIN_AVIF)]
            ziele += [(zwischen_avif[s], (s, ZWISCHEN_QUALITAET)) for s in stufen]
        return ziele

    with Image.open(pfad) as bild:
        datum = aufnahmedatum(bild, pfad)
        schwarzweiss = laenge = None
        if gross.exists():
            with Image.open(gross) as fertig_gross:
                schwarzweiss, laenge = ist_schwarzweiss(fertig_gross), max(fertig_gross.size)
        if any(not z.exists() for z, _ in ziele_fuer(schwarzweiss, laenge)):
            print(f"  neu: {pfad.name}")
            fertig = aufbereiten(bild)
            if flaeche:
                abdecken(fertig, flaeche)
            if ausschnitt:
                fertig = zuschneiden(fertig, ausschnitt)
            schwarzweiss, laenge = ist_schwarzweiss(fertig), min(GROSS[0], max(fertig.size))
            for ziel, vorgabe in ziele_fuer(schwarzweiss, laenge):
                if not ziel.exists():
                    speichern(fertig, ziel, vorgabe)
    with Image.open(gross) as bild:
        breite, hoehe = bild.size
    r = breite / hoehe
    satz = lambda paare: [[round(min(breite, s * min(1, r))), p] for s, p in paare if p.exists()]
    stufen = {
        "webp": satz([(KLEIN[0], klein), *zwischen_webp.items(), (GROSS[0], gross)]),
        "avif": satz([(KLEIN[0], klein_avif), *zwischen_avif.items(), (GROSS[0], gross_avif)])
                if gross_avif.exists() else [],
    }
    avif = {"gross": gross_avif, "klein": klein_avif} if gross_avif.exists() and klein_avif.exists() else None
    return {"datum": datum, "name": pfad.name, "gross": gross, "klein": klein, "avif": avif,
            "stufen": stufen, "b": breite, "h": hoehe, "platzhalter": platzhalter(klein)}


def originale_nummerieren(pfade, alle=False):
    """Benennt Originale in 1.jpg, 2.jpg … um (älteste zuerst), damit ihre Dateinamen
    (Datum, Kameraeinstellungen …) nicht über texte.ini öffentlich werden.
    Normal werden nur neue Fotos umbenannt, deren Name noch keine reine Zahl ist;
    die Abschnitte in texte.ini werden mit umbenannt. Die alten Namen stehen in umbenennung.txt."""
    fertig = [p for p in pfade if p.stem.isdigit()]
    neu = pfade if alle else [p for p in pfade if not p.stem.isdigit()]
    if not neu:
        return pfade
    def datum(p):
        with Image.open(p) as bild:
            return aufnahmedatum(bild, p), p.name
    neu = sorted(neu, key=datum)
    nummer = 0 if alle else max((int(p.stem) for p in fertig), default=0)
    zuordnung = [(p, ORIGINALE / f"{nummer + i + 1}{p.suffix.lower()}") for i, p in enumerate(neu)]
    # erst auf Zwischennamen, damit sich alte und neue Nummern nicht in die Quere kommen
    zwischen = [(p.rename(p.with_name(f"~umbenennen-{i}{p.suffix}")), ziel) for i, (p, ziel) in enumerate(zuordnung)]
    for z, ziel in zwischen:
        z.rename(ziel)
    text = TEXTE.read_text("utf-8-sig") if TEXTE.exists() else ""
    marke = {alt.name: f"\x00{i}\x00" for i, (alt, _) in enumerate(zuordnung)}
    for alt, _ in zuordnung:
        text = re.sub(rf"^\[{re.escape(alt.name)}\][ \t]*$", f"[{marke[alt.name]}]", text, flags=re.M)
    for alt, ziel in zuordnung:
        text = text.replace(f"[{marke[alt.name]}]", f"[{ziel.name}]")
    if TEXTE.exists():
        TEXTE.write_text(text, "utf-8")
    with UMBENENNUNG.open("a", encoding="utf-8") as datei:
        for alt, ziel in zuordnung:
            datei.write(f"{ziel.name}\t<- {alt.name}\n")
            print(f"  umbenannt: {alt.name} -> {ziel.name}")
    return sorted(p for p in ORIGINALE.iterdir() if p.suffix.lower() in ENDUNGEN)


def texte_laden(namen):
    """Liest texte.ini und hängt für neue Fotos leere Einträge an."""
    if not TEXTE.exists():
        TEXTE.write_text(
            "# Texte zu den Fotos. Leere Felder werden auf der Seite nicht angezeigt.\n"
            "# Mehrzeilige Texte: Folgezeilen mit Leerzeichen einrücken.\n"
            "# Nur bei Bedarf, Angaben in Prozent des ganzen Bildes:\n"
            "#   ausschnitt = links oben rechts unten\n"
            "#   abdecken = x y x y x y x y   (Ecken der Fläche, die überdeckt wird)\n"
            "# kategorie: " + ", ".join(KATEGORIEN) + " (mehrere mit Komma trennen)\n"
            "# thema: optional, Sammelbegriff für Google, z. B. Weihnachtsmarkt Bad Bentheim.\n"
            "#   Alle Fotos mit gleichem Thema bekommen eine gemeinsame Seite (mehrere mit Komma trennen).\n",
            encoding="utf-8")
    texte = configparser.ConfigParser(interpolation=None)
    texte.read(TEXTE, encoding="utf-8-sig")
    neu = [n for n in namen if not texte.has_section(n)]
    if neu:
        with TEXTE.open("a", encoding="utf-8") as datei:
            for name in neu:
                datei.write(f"\n[{name}]\ntitel =\nort =\nkategorie =\nthema =\ntext =\n")
    return texte


# Originalfotos und Rohdaten haben im Website-Ordner nichts zu suchen.
FALSCH_ABGELEGT = (ENDUNGEN - {".webp"}) | {
    ".heic", ".heif", ".dng", ".raw", ".cr2", ".cr3", ".nef", ".arw", ".orf", ".rw2", ".raf"}


def falsch_abgelegt():
    """Fotos, die im Ordner docs liegen statt in originale."""
    return sorted(p for p in DOCS.rglob("*")
                  if p.is_file() and p != VORSCHAU and p not in LOGOS and (p.suffix.lower() in FALSCH_ABGELEGT
                                      or (p.suffix.lower() == ".webp" and p.parent != BILDER)))


def kategorien_lesen(name, angabe):
    """Ordnet "porträt, Natur" den festen Kategorien zu und meldet Tippfehler."""
    gefunden = []
    for teil in (t.strip() for t in angabe.split(",")):
        passend = [k for k in KATEGORIEN if k.lower() == teil.lower()]
        if passend:
            gefunden.append(passend[0])
        elif teil:
            print(f"  Unbekannte Kategorie bei {name}: {teil} (möglich: {', '.join(KATEGORIEN)})")
    return gefunden


ART = {"Porträt": "Porträtfoto", "Natur": "Naturfoto"}
THEMEN = DOCS / "thema"           # eine Sammelseite je Thema (z. B. Weihnachtsmarkt Bad Bentheim)
e = lambda t: html.escape(t, quote=True)
def pfeil_svg(richtung):
    """Filigraner Pfeil wie der Strich unter dem Namen: 1 px, weit geöffnet (rund 130°),
    an den Enden weich auslaufend, an der Spitze am hellsten."""
    punkte = "1,1 15,32 1,63" if richtung == "weiter" else "15,1 1,32 15,63"
    return (f'<svg viewBox="0 0 16 64" aria-hidden="true"><defs>'
            f'<linearGradient id="verlauf-{richtung}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="64">'
            f'<stop offset="0" stop-color="currentColor" stop-opacity="0"/>'
            f'<stop offset=".3" stop-color="currentColor"/><stop offset=".7" stop-color="currentColor"/>'
            f'<stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>'
            f'<polyline points="{punkte}" stroke="url(#verlauf-{richtung})"/></svg>')


INSTAGRAM_SVG = """<svg viewBox="0 0 24 24" aria-hidden="true">
      <rect x="2.5" y="2.5" width="19" height="19" rx="5.5"/>
      <circle cx="12" cy="12" r="4.6"/>
      <circle class="punkt" cx="17.4" cy="6.6" r="1.2"/>
    </svg>"""


def seitenkopf(titel, beschreibung, url, bild, b, h, bild_alt, json_ld):
    """<head> und Kopfzeile, gleich für Foto- und Themenseiten (liegen eine Ebene tiefer)."""
    daten = json.dumps(json_ld, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(titel)}</title>
<meta name="description" content="{e(beschreibung)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="de_DE">
<meta property="og:site_name" content="Atelier Musiol">
<meta property="og:title" content="{e(titel)}">
<meta property="og:description" content="{e(beschreibung)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{bild}">
<meta property="og:image:width" content="{b}">
<meta property="og:image:height" content="{h}">
<meta property="og:image:alt" content="{e(bild_alt)}">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">
{daten}
</script>
<meta name="theme-color" content="#080808">
<link rel="preload" href="../schrift/musiol-fein.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="../schrift/cormorant-garamond.woff2" as="font" type="font/woff2" crossorigin>
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon-96.png" type="image/png" sizes="96x96">
<link rel="icon" href="/logo-192.png" type="image/png" sizes="192x192">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="../style.css">
</head>
<body>
<!-- Wird von fotos.py erzeugt, nicht von Hand ändern. -->
"""


def seitenfuss(skript, vollbild=False):
    vollbild = '\n<script src="../vollbild.js"></script>' if vollbild else ""
    return f"""
<footer class="fuss">
  <a class="instagram" href="https://www.instagram.com/atelier.musiol" target="_blank" rel="noopener" aria-label="Atelier Musiol auf Instagram">
    {INSTAGRAM_SVG}
  </a>
  <span>© Atelier Musiol · Steinfurt, Münsterland</span>
  <a href="../impressum.html">Impressum</a>
  <a href="../datenschutz.html">Datenschutz</a>
</footer>

<script src="../licht.js"></script>{vollbild}
<script>
{skript}
</script>
<!-- Besucherzählung ohne Cookies (GoatCounter) -->
<script data-goatcounter="https://ateliermusiol.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""


def kopfzeile(liste):
    links = "".join(f'<a href="../index.html#{kurzname(k)}">{e(k)}</a>'
                    for k in KATEGORIEN if any(k in f["kategorien"] for f in liste))
    # Schlanker Knopf oben links zurück zur Galerie (vollbild.js lässt die Galerie
    # dann genau beim zuletzt angesehenen Foto stehen).
    zurueck = ('<a class="galerie-knopf" href="../index.html" data-zur-galerie>'
               '<svg viewBox="0 0 8 32" aria-hidden="true"><polyline points="7,1 1,16 7,31"/></svg>'
               '<span>Galerie</span></a>')
    return f"""<header class="kopf">
  {zurueck}
  <a class="name" href="../index.html"><span class="atelier">Atelier</span> <span class="musiol">Musiol</span></a>
  <nav class="kategorien" aria-label="Kategorien"><a href="../index.html#alle">Alle</a>{links}</nav>
</header>
"""


def bild_daten(f, name):
    daten = {"@type": "ImageObject", "name": name,
             "contentUrl": f"{ADRESSE}/{f['gross']}", "thumbnailUrl": f"{ADRESSE}/{f['klein']}",
             "width": f["b"], "height": f["h"], "url": f"{ADRESSE}/{f['seite']}",
             "creator": {"@type": "Person", "name": URHEBER, "url": f"{ADRESSE}/"},
             "creditText": URHEBER, "copyrightNotice": f"© {URHEBER}",
             # Nutzungsrechte: Hinweis zum Urheberrecht und wie man anfragt (Impressum)
             "license": f"{ADRESSE}/impressum.html#urheberrecht",
             "acquireLicensePage": f"{ADRESSE}/impressum.html#urheberrecht"}
    if f["ort"]:
        daten["contentLocation"] = {"@type": "Place", "name": f["ort"]}
    if f["themen"]:
        daten["keywords"] = ", ".join(f["themen"])
    return daten


def name_fuer_google(f):
    """Titel plus Thema (sonst Ort): "Weihnachtsgrün – Weihnachtsmarkt Bad Bentheim"."""
    titel = f["titel"] or "Foto"
    zusatz = f["themen"][0] if f["themen"] else f["ort"]
    return f"{titel} – {zusatz}" if zusatz else titel


def platzhalter(klein):
    """Winzige, weichgezeichnete Fassung des Fotos (wenige hundert Byte), die sofort
    erscheint, bis das echte Foto geladen ist: als SVG mit eingebettetem Mini-Bild."""
    with Image.open(klein) as bild:
        mini = bild.convert("RGB")
    mini.thumbnail((24, 24), Image.Resampling.LANCZOS)
    puffer = io.BytesIO()
    mini.save(puffer, "WEBP", quality=60)
    b, h = mini.size
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {b} {h}' preserveAspectRatio='none'>"
           f"<filter id='w' x='0' y='0' width='1' height='1'><feGaussianBlur stdDeviation='.8'/>"
           f"<feComponentTransfer><feFuncA type='discrete' tableValues='1 1'/></feComponentTransfer></filter>"
           f"<image width='{b}' height='{h}' preserveAspectRatio='none' filter='url(#w)' "
           f"href='data:image/webp;base64,{base64.b64encode(puffer.getvalue()).decode()}'/></svg>")
    return "data:image/svg+xml," + urllib.parse.quote(svg, safe=" /=:;,+()")


def srcset(f, pfad="../", art="webp"):
    return ", ".join(f"{pfad}{datei} {breite}w" for breite, datei in f["stufen"][art])


def bild_html(f, sizes, pfad="../", src="klein", zusatz=""):
    """<picture>: AVIF für Browser, die es können, sonst WebP. Mit Platzhalter im Hintergrund."""
    quelle = (f'<source type="image/avif" srcset="{srcset(f, pfad, "avif")}" sizes="{sizes}">'
              if f["stufen"]["avif"] else "")
    return (f'<picture>{quelle}<img src="{pfad}{f[src]}" srcset="{srcset(f, pfad)}" sizes="{sizes}" '
            f'width="{f["b"]}" height="{f["h"]}" style="background-image: url(&quot;{f["platzhalter"]}&quot;)"{zusatz}></picture>')


def schreiben(ziel, inhalt):
    if not ziel.exists() or ziel.read_text("utf-8") != inhalt:
        ziel.write_text(inhalt, "utf-8")


def aufraeumen(ordner, geschrieben):
    for alt in ordner.glob("*.html"):  # Seiten, die es nicht mehr gibt, löschen
        if alt not in geschrieben:
            alt.unlink()


def foto_sizes(f):
    """Wie breit das Foto auf seiner Seite wirklich erscheint: höchstens Bildschirmbreite, und so
    hoch, dass Titel und Angaben noch darunter passen (vollbild.js). Lieber etwas zu groß
    geschätzt (360 px statt der gemessenen 435–495 px für Kopf und Angaben), damit es nie unscharf wird."""
    return f"min(100vw, calc({f['b'] / f['h']:.4f} * max(240px, 100vh - 360px)))"


def vorladen(f):
    """Angaben am Pfeil, damit vollbild.js das nächste Foto schon im Voraus laden kann."""
    avif = f' data-avif="{srcset(f, "../", "avif")}"' if f["stufen"]["avif"] else ""
    return f'data-webp="{srcset(f)}"{avif} data-sizes="{foto_sizes(f)}" '


def seiten_erzeugen(liste):
    """Schreibt docs/foto/<name>.html: eine eigene Seite je Foto mit Titel, Ort und Text,
    damit Google jedes Foto einzeln findet (z. B. bei der Suche nach "Bagno Steinfurt")."""
    SEITEN.mkdir(exist_ok=True)
    kopf = kopfzeile(liste)
    geschrieben = set()
    for nr, f in enumerate(liste):
        titel = f["titel"] or "Foto"
        name = name_fuer_google(f)
        art = next((ART[k] for k in f["kategorien"] if k in ART), "Foto")
        beschreibung = f"{art} „{titel}“" + (f" – {f['ort']}" if f["ort"] else "") + "."
        if f["themen"]:
            beschreibung += f" Aus der Serie {f['themen'][0]}."
        beschreibung += " Fotografie von Atelier Musiol aus Steinfurt im Münsterland."
        if f["text"]:
            beschreibung = " ".join(f["text"].split()) + " – " + beschreibung
        url = f"{ADRESSE}/{f['seite']}"
        json_ld = {"@context": "https://schema.org", **bild_daten(f, name), "description": beschreibung}
        blaettern = '<a href="../index.html" data-zur-galerie>Alle Fotos</a>'
        # Pfeile am Foto: blättern im Kreis, nach dem letzten kommt wieder das erste.
        pfeile = ""
        if len(liste) > 1:
            links, rechts = liste[nr - 1], liste[(nr + 1) % len(liste)]
            pfeile = (f'\n      <a class="pfeil zurueck" href="../{links["seite"]}" {vorladen(links)}'
                      f'aria-label="Vorheriges Foto: {e(links["titel"] or "Foto")}">{pfeil_svg("zurueck")}</a>'
                      f'\n      <a class="pfeil weiter" href="../{rechts["seite"]}" {vorladen(rechts)}'
                      f'aria-label="Nächstes Foto: {e(rechts["titel"] or "Foto")}">{pfeil_svg("weiter")}</a>'
                      f'\n      <link rel="prefetch" href="../{rechts["seite"]}">')
        text = f'\n      <p>{e(f["text"])}</p>' if f["text"] else ""
        ort = f'\n      <span class="ort">{e(f["ort"])}</span>' if f["ort"] else ""
        themen = ""
        if f["themen"]:
            themen = '\n      <span class="themen"><span class="vorsatz">Weitere Fotos:</span> ' + '<span class="trenner"> · </span>'.join(
                f'<a href="../thema/{kurzname(t)}.html">{e(t)}</a>' for t in f["themen"]) + "</span>"
        seite = seitenkopf(f"{name} | Atelier Musiol – Fotografie", beschreibung, url,
                           f"{ADRESSE}/{f['gross']}", f["b"], f["h"], name, json_ld) + kopf + f"""
<main class="einzeln">
  <figure>
    <div class="foto" id="foto" style="--r: {f['b'] / f['h']:.5f}; --b: {f['b']}">
      {bild_html(f, foto_sizes(f), src="gross", zusatz=f' alt="{e(name)}" fetchpriority="high"' + (f' data-vollbild="../{f["avif"]["gross"]}"' if f.get("avif") else ""))}{pfeile}
    </div>
    <figcaption class="angaben">
      <h1>{e(titel)}</h1>{ort}{text}{themen}
      <span class="urheber">Foto: Atelier Musiol<a class="instagram klein" href="https://www.instagram.com/atelier.musiol" target="_blank" rel="noopener" aria-label="Atelier Musiol auf Instagram">{INSTAGRAM_SVG}</a></span>
    </figcaption>
  </figure>
  <nav class="blaettern" aria-label="Weitere Fotos">{blaettern}</nav>
</main>
""" + seitenfuss(f'lichtAnbringen(document.getElementById("foto"), document.querySelector("#foto img"),\n'
                 f'               {{ klein: "{f["gross"]}", b: {f["b"]}, h: {f["h"]} }});', vollbild=True)
        ziel = DOCS / f["seite"]
        schreiben(ziel, seite)
        geschrieben.add(ziel)
    aufraeumen(SEITEN, geschrieben)


def themen_sammeln(liste):
    themen = {}
    for f in liste:
        for t in f["themen"]:
            themen.setdefault(t, []).append(f)
    return themen


def einleitungen_laden():
    texte = configparser.ConfigParser(interpolation=None)
    texte.optionxform = str
    if THEMEN_TEXTE.exists():
        texte.read(THEMEN_TEXTE, encoding="utf-8-sig")
    return {t: texte.get(t, "einleitung", fallback="").strip() for t in texte.sections()}


def themenliste(liste, pfad="", aktuell=None):
    """Zeile "Orte & Themen" mit Links zu allen Sammelseiten (Startseite und Themenseiten).
    Reihenfolge: Themen mit den meisten Fotos zuerst."""
    themen = sorted(themen_sammeln(liste).items(), key=lambda t: (-len(t[1]), t[0]))
    if not themen:
        return ""
    links = "\n    ".join(
        f'<a href="{pfad}thema/{kurzname(t)}.html"' + (' aria-current="page"' if t == aktuell else "") + f">{e(t)}</a>"
        for t, _ in themen)
    return f"""<nav class="themenliste" aria-labelledby="themenliste">
  <h2 id="themenliste">Orte &amp; Themen</h2>
  <p>
    {links}
  </p>
</nav>"""


def startseite_ergaenzen(liste):
    """Setzt die Themen-Zeile in index.html zwischen die beiden Markierungen."""
    seite = DOCS / "index.html"
    alt = seite.read_text("utf-8")
    neu = re.sub(r"(<!-- THEMEN-ANFANG[^>]*-->\n).*?(<!-- THEMEN-ENDE -->)",
                 lambda m: m[1] + themenliste(liste) + "\n" + m[2], alt, flags=re.S)
    if neu != alt:
        seite.write_text(neu, "utf-8")


def themenseiten_erzeugen(liste):
    """Schreibt docs/thema/<name>.html: alle Fotos eines Themas auf einer Seite,
    z. B. "Weihnachtsmarkt Bad Bentheim" – passend zu dem, was Leute bei Google suchen."""
    THEMEN.mkdir(exist_ok=True)
    kopf = kopfzeile(liste)
    einleitungen = einleitungen_laden()
    geschrieben = set()
    for thema, fotos in themen_sammeln(liste).items():
        url = f"{ADRESSE}/thema/{kurzname(thema)}.html"
        anzahl = f"{len(fotos)} Foto" + ("s" if len(fotos) != 1 else "")
        einleitung = " ".join(einleitungen.get(thema, "").split())
        beschreibung = (f"{thema}: {anzahl} von Atelier Musiol – "
                        + ", ".join(f"„{f['titel'] or 'Foto'}“" for f in fotos)
                        + ". Fotografie aus Steinfurt im Münsterland.")
        if einleitung:
            beschreibung = f"{einleitung} {anzahl} von Atelier Musiol."
        json_ld = {"@context": "https://schema.org", "@type": "CollectionPage",
                   "name": f"{thema} – Fotos", "description": beschreibung, "url": url,
                   "inLanguage": "de", "isPartOf": {"@id": f"{ADRESSE}/#website"},
                   "about": thema,
                   "image": [bild_daten(f, name_fuer_google(f)) for f in fotos]}
        werke = ""
        for nr, f in enumerate(fotos):
            ort = f' <span class="ort">{e(f["ort"])}</span>' if f["ort"] else ""
            werke += f"""
    <figure class="werk">
      <a class="foto" href="../{f['seite']}" style="--r: {f['b'] / f['h']:.5f}">
        {bild_html(f, "(max-width: 640px) 90vw, 40vw", zusatz=f' alt="{e(name_fuer_google(f))}" loading="{"eager" if nr < 2 else "lazy"}"')}
      </a>
      <figcaption><b>{e(f['titel'] or 'Foto')}</b>{ort}</figcaption>
    </figure>"""
        erstes = fotos[0]
        seite = seitenkopf(f"{thema} – Fotos | Atelier Musiol – Fotografie", beschreibung, url,
                           f"{ADRESSE}/{erstes['gross']}", erstes["b"], erstes["h"],
                           name_fuer_google(erstes), json_ld) + kopf + f"""
<main class="thema">
  <header class="thema-kopf">
    <h1>{e(thema)}</h1>
    <p>{anzahl} von Atelier Musiol</p>{f'{chr(10)}    <p class="einleitung">{e(einleitung)}</p>' if einleitung else ""}
  </header>
  <div class="sammlung">{werke}
  </div>
  <nav class="blaettern" aria-label="Weitere Fotos"><a href="../index.html">Alle Fotos</a></nav>
  {themenliste(liste, "../", thema)}
</main>
""" + seitenfuss("for (const a of document.querySelectorAll('.sammlung .foto')) {\n"
                 "  const img = a.querySelector('img');\n"
                 "  lichtAnbringen(a, img, { klein: img.getAttribute('src'), b: img.width, h: img.height });\n}")
        ziel = THEMEN / f"{kurzname(thema)}.html"
        schreiben(ziel, seite)
        geschrieben.add(ziel)
    aufraeumen(THEMEN, geschrieben)


def sitemap_schreiben(liste):
    """Liste aller Seiten und Fotos für Google (mit Bildern, für Google Bilder)."""
    bild = lambda f: f"    <image:image><image:loc>{ADRESSE}/{f['gross']}</image:loc></image:image>\n"
    eintrag = lambda adresse, fotos: f"  <url>\n    <loc>{adresse}</loc>\n" + "".join(bild(f) for f in fotos) + "  </url>\n"
    teile = ['<?xml version="1.0" encoding="UTF-8"?>\n'
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
             '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n',
             eintrag(f"{ADRESSE}/", liste)]
    for thema, fotos in themen_sammeln(liste).items():
        teile.append(eintrag(f"{ADRESSE}/thema/{kurzname(thema)}.html", fotos))
    for f in liste:
        teile.append(eintrag(f"{ADRESSE}/{f['seite']}", [f]))
    teile.append("</urlset>\n")
    schreiben(DOCS / "sitemap.xml", "".join(teile))


def vorschau_erzeugen(fotos, liste):
    """Vorschaubild 1200 × 630 für geteilte Links: das Foto VORSCHAU_TITEL,
    sonst das neueste Querformat. Nimmt die bereinigte WebP-Fassung, also ohne Metadaten."""
    quer = [f for f in fotos if f["b"] / f["h"] >= 1.2] or fotos
    gewaehlt = [f for f, l in zip(fotos, liste) if l["titel"] == VORSCHAU_TITEL] or quer
    with Image.open(gewaehlt[0]["gross"]) as bild:
        # etwas mehr vom oberen Rand zeigen (beim Ahornblatt sonst die Spitze angeschnitten)
        bild = ImageOps.fit(bild.convert("RGB"), (1200, 630), Image.Resampling.LANCZOS, centering=(0.5, 0.3))
        puffer = io.BytesIO()
        bild.save(puffer, "JPEG", quality=85, optimize=True, progressive=True)
    if not VORSCHAU.exists() or VORSCHAU.read_bytes() != puffer.getvalue():
        VORSCHAU.write_bytes(puffer.getvalue())
    # Version an die Adresse hängen, damit WhatsApp, Facebook & Co. ein neues Bild neu laden.
    version = hashlib.sha256(VORSCHAU.read_bytes()).hexdigest()[:8]
    for seite in DOCS.glob("*.html"):
        alt = seite.read_text("utf-8")
        neu = re.sub(r'(/vorschau\.jpg)(\?v=[0-9a-f]*)?"', rf'\1?v={version}"', alt)
        if neu != alt:
            seite.write_text(neu, "utf-8")


def versionen_setzen():
    """Hängt an style.css, fotos.js und galerie.js in den Seiten eine Version an
    (z. B. style.css?v=1a2b3c4d). Ändert sich eine Datei, ändert sich die Version,
    und Handys laden sie neu, statt die alte aus ihrem Zwischenspeicher zu nehmen."""
    versionen = {name: hashlib.sha256((DOCS / name).read_bytes()).hexdigest()[:8]
                 for name in ("style.css", "fotos.js", "licht.js", "galerie.js", "vollbild.js")}
    for seite in [*DOCS.glob("*.html"), *SEITEN.glob("*.html"), *THEMEN.glob("*.html")]:
        alt = seite.read_text("utf-8")
        neu = re.sub(r'(href|src)="((?:\.\./)?)(style\.css|fotos\.js|licht\.js|galerie\.js|vollbild\.js)(\?v=[0-9a-f]*)?"',
                     lambda m: f'{m[1]}="{m[2]}{m[3]}?v={versionen[m[3]]}"', alt)
        if neu != alt:
            seite.write_text(neu, "utf-8")


def main():
    ORIGINALE.mkdir(exist_ok=True)
    BILDER.mkdir(parents=True, exist_ok=True)
    falsch = falsch_abgelegt()
    if falsch:
        print("ACHTUNG: Diese Fotos liegen im Website-Ordner \"docs\" und würden")
        print("sonst in voller Größe und mit allen Metadaten veröffentlicht:\n")
        for p in falsch:
            print(f"  {p.relative_to(BASIS)}")
        print('\nBitte verschiebe sie in den Ordner "originale" und starte das Skript neu.')
        print("Die Website bleibt unverändert.")
        return 1
    pfade = sorted(p for p in ORIGINALE.iterdir() if p.suffix.lower() in ENDUNGEN)
    for p in ORIGINALE.iterdir():
        if p.is_file() and p.suffix.lower() not in ENDUNGEN and p.name.lower() not in {"desktop.ini", "thumbs.db"}:
            print(f"  übersprungen (kein JPG, PNG, TIFF oder WebP): {p.name}")
    if not pfade:
        print('Keine Fotos in "originale" gefunden. Die Seite bleibt unverändert.')
        return 1

    pfade = originale_nummerieren(pfade, alle="--alle-nummerieren" in sys.argv)
    try:
        texte = texte_laden([p.name for p in pfade])
    except configparser.Error as fehler:
        print(f"In texte.ini stimmt etwas nicht, die Seite bleibt unverändert:\n{fehler}")
        return 1

    fotos, fehler, vergeben = [], 0, set()
    for pfad in pfade:
        try:
            feld = lambda f: texte.get(pfad.name, f, fallback="").strip()
            flaeche, ausschnitt = feld("abdecken"), feld("ausschnitt")
            kennung = kennung_von(pfad, flaeche, ausschnitt)
            seite = kurzname(feld("seite") or f"{feld('titel')} {feld('ort')}") or "foto"
            if seite in vergeben:  # zwei Fotos mit gleichem Titel und Ort
                seite = f"{seite}-{kennung[:4]}"
            vergeben.add(seite)
            foto = verarbeiten(pfad, f"{seite}-{kennung}", flaeche, ausschnitt)
            foto["seite"] = f"foto/{seite}.html"
            fotos.append(foto)
        except (OSError, ValueError, Image.DecompressionBombError) as grund:
            fehler += 1
            print(f"  FEHLER bei {pfad.name}: {grund}")
    if not fotos:
        print("Kein Foto konnte verarbeitet werden. Die Seite bleibt unverändert.")
        return 1

    fotos.sort(key=lambda f: (f["datum"], f["name"]), reverse=True)  # neueste zuerst
    liste = [{
        "klein": f"bilder/{f['klein'].name}", "gross": f"bilder/{f['gross'].name}",
        "avif": {k: f"bilder/{v.name}" for k, v in f["avif"].items()} if f["avif"] else None,
        "stufen": {art: [[b, f"bilder/{p.name}"] for b, p in paare] for art, paare in f["stufen"].items()},
        "platzhalter": f["platzhalter"],
        "b": f["b"], "h": f["h"],
        **{feld: texte.get(f["name"], feld, fallback="").strip() for feld in ("titel", "ort", "text")},
        "kategorien": kategorien_lesen(f["name"], texte.get(f["name"], "kategorie", fallback="")),
        "seite": f["seite"],
        "themen": [t.strip() for t in texte.get(f["name"], "thema", fallback="").split(",") if t.strip()],
    } for f in fotos]
    (DOCS / "fotos.js").write_text(
        "// Wird von fotos.py erzeugt, nicht von Hand ändern.\nwindow.FOTOS = "
        + json.dumps(liste, ensure_ascii=False, indent=1) + ";\nwindow.KATEGORIEN = "
        + json.dumps(KATEGORIEN, ensure_ascii=False) + ";\n", encoding="utf-8")

    vorschau_erzeugen(fotos, liste)
    if not fehler:  # bei Fehlern fehlen Fotos in der Liste: dann Seiten nicht anfassen
        seiten_erzeugen(liste)
        themenseiten_erzeugen(liste)
        startseite_ergaenzen(liste)
        sitemap_schreiben(liste)
    versionen_setzen()

    if not fehler:  # Bilder entfernter Fotos aufräumen
        gebraucht = {p for f in fotos for paare in f["stufen"].values() for _, p in paare}
        for alt in [*BILDER.glob("*.webp"), *BILDER.glob("*.avif")]:
            if alt not in gebraucht:
                try:
                    alt.unlink()
                except PermissionError:
                    print(f"  {alt.name} ist gerade geöffnet und wird beim nächsten Mal gelöscht.")

    mb = sum(p.stat().st_size for p in DOCS.rglob("*") if p.is_file()) / 1e6
    print(f"Fertig: {len(fotos)} Fotos, {mb:.1f} von {GRENZE_MB} MB belegt.")
    if mb > 0.9 * GRENZE_MB:
        print("Achtung: Der Speicherplatz bei GitHub Pages wird knapp.")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
