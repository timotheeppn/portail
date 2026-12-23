#!/usr/bin/env python3
"""
=======================================================================
ranger-artefact.py — RANGE UN ARTEFACT CLAUDE DANS LE PORTAIL
-----------------------------------------------------------------------
  python3 scripts/ranger-artefact.py <fichier> <destination> --source <url> --maj <AAAA-MM-JJ> [--titre "…"]

  <fichier>      ce qu'on a téléchargé de claude.ai :
                   - une page HTML (artefact « page ») : copiée telle quelle ;
                   - un export Word d'un document Docs (.docx, ou le fichier
                     JSON du connecteur Claude Docs qui le contient en base64) :
                     converti en page HTML lisible (titres, listes, tableaux,
                     liens, code, cases à cocher, images).
  <destination>  espace/catégorie/groupe/nom, ex. perso/PROJETS/JARVIS/carte
                 ou revision/GI03/SH30/caf-stade-brestois (sans .html)

Résultat : data/<destination>.html, avec en tête trois balises lues par le
serveur : hub:source (adresse de l'original), hub:maj (date) et, pour un
Docs, claude:search (résumé). Le registre data/sources.json garde, pour
chaque copie, son original et sa date : la mise à jour automatique ne
recopie que ce qui a changé.
=======================================================================
"""
import argparse
import base64
import html
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent.parent
DATA = HUB_DIR / "data"
REGISTRE = DATA / "sources.json"
NOM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


# ---------------------------------------------------------------------
# Docs (Word) -> HTML
# ---------------------------------------------------------------------
def lire_docx(fichier: Path) -> bytes:
    """Le .docx lui-même, ou l'export du connecteur (JSON avec bytes_b64)."""
    brut = fichier.read_bytes()
    if brut[:2] == b"PK":
        return brut
    d = json.loads(brut)
    return base64.b64decode((d.get("data") or d)["bytes_b64"])


def formats_listes(z):
    """numId -> {niveau: 'bullet' | 'decimal' | …} (numbering.xml)."""
    try:
        n = ET.fromstring(z.read("word/numbering.xml"))
    except KeyError:
        return {}
    abstraits = {}
    for ab in n.findall(f"{W}abstractNum"):
        niveaux = {}
        for lvl in ab.findall(f"{W}lvl"):
            fmt = lvl.find(f"{W}numFmt")
            niveaux[lvl.get(f"{W}ilvl")] = fmt.get(f"{W}val") if fmt is not None else "bullet"
        abstraits[ab.get(f"{W}abstractNumId")] = niveaux
    out = {}
    for num in n.findall(f"{W}num"):
        ref = num.find(f"{W}abstractNumId")
        if ref is not None:
            out[num.get(f"{W}numId")] = abstraits.get(ref.get(f"{W}val"), {})
    return out


def docx_en_html(donnees: bytes):
    """Renvoie (titre, résumé, corps HTML)."""
    z = zipfile.ZipFile(io.BytesIO(donnees))
    doc = ET.fromstring(z.read("word/document.xml"))
    rels = {}
    for rel in ET.fromstring(z.read("word/_rels/document.xml.rels")):
        rels[rel.get("Id")] = rel.get("Target")
    listes = formats_listes(z)

    def image(blip_id):
        cible = rels.get(blip_id, "")
        try:
            octets = z.read("word/" + cible)
        except KeyError:
            return ""
        ext = cible.rsplit(".", 1)[-1].lower()
        mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
                "svg": "image/svg+xml", "webp": "image/webp"}.get(ext)
        if not mime:
            return ""
        return f'<img src="data:{mime};base64,{base64.b64encode(octets).decode()}" alt="">'

    def runs(el):
        """Texte d'un paragraphe (ou d'un lien), avec gras, italique, code, liens."""
        out = []
        for enfant in el:
            if enfant.tag == f"{W}hyperlink":
                cible = rels.get(enfant.get(f"{R}id"), "")
                texte = runs(enfant)
                out.append(f'<a href="{html.escape(cible)}" target="_blank" rel="noopener noreferrer">{texte}</a>'
                           if re.match(r"https?://", cible) else texte)
            elif enfant.tag == f"{W}r":
                rpr = enfant.find(f"{W}rPr")
                style = rpr.find(f"{W}rStyle").get(f"{W}val") if rpr is not None and rpr.find(f"{W}rStyle") is not None else ""
                morceaux = []
                for x in enfant:
                    if x.tag == f"{W}t":
                        morceaux.append(html.escape(x.text or ""))
                    elif x.tag in (f"{W}br", f"{W}cr"):
                        morceaux.append("<br>")
                    elif x.tag == f"{W}tab":
                        morceaux.append(" ")
                    elif x.tag == f"{W}drawing":
                        blip = x.find(f".//{A}blip")
                        if blip is not None:
                            morceaux.append(image(blip.get(f"{R}embed")))
                t = "".join(morceaux)
                if not t:
                    continue
                if style == "CodeChar":
                    t = f"<code>{t}</code>"
                if rpr is not None and rpr.find(f"{W}i") is not None:
                    t = f"<em>{t}</em>"
                if rpr is not None and rpr.find(f"{W}b") is not None and style != "TableHead":
                    t = f"<strong>{t}</strong>"
                if rpr is not None and rpr.find(f"{W}strike") is not None:
                    t = f"<s>{t}</s>"
                out.append(t)
        return "".join(out)

    corps, titre, resume = [], "", ""
    pile = []  # listes ouvertes : (balise, niveau)

    def ferme_listes(jusqua=-1):
        while pile and pile[-1][1] > jusqua:
            corps.append(f"</li></{pile.pop()[0]}>")

    for bloc in doc.find(f"{W}body"):
        if bloc.tag == f"{W}tbl":
            ferme_listes()
            lignes = []
            for tr in bloc.findall(f"{W}tr"):
                entete = tr.find(f"{W}trPr/{W}tblHeader") is not None
                cellules = []
                for tc in tr.findall(f"{W}tc"):
                    contenu = "<br>".join(runs(p) for p in tc.findall(f"{W}p") if runs(p))
                    cellules.append(f"<{'th' if entete else 'td'}>{contenu}</{'th' if entete else 'td'}>")
                lignes.append("<tr>" + "".join(cellules) + "</tr>")
            corps.append('<div class="tableau"><table>' + "".join(lignes) + "</table></div>")
            continue
        if bloc.tag != f"{W}p":
            continue
        ppr = bloc.find(f"{W}pPr")
        style = ""
        num = None
        if ppr is not None:
            ps = ppr.find(f"{W}pStyle")
            style = ps.get(f"{W}val") if ps is not None else ""
            np_ = ppr.find(f"{W}numPr")
            if np_ is not None and np_.find(f"{W}numId") is not None:
                niv = int(np_.find(f"{W}ilvl").get(f"{W}val")) if np_.find(f"{W}ilvl") is not None else 0
                num = (np_.find(f"{W}numId").get(f"{W}val"), niv)
        texte = runs(bloc)
        if num:
            fmt = listes.get(num[0], {}).get(str(num[1]), "bullet")
            balise = "ul" if fmt == "bullet" else "ol"
            if pile and pile[-1][1] == num[1] and pile[-1][0] != balise:
                ferme_listes(num[1] - 1)
            if not pile or pile[-1][1] < num[1]:
                corps.append(f"<{balise}><li>")
                pile.append((balise, num[1]))
            else:
                ferme_listes(num[1])
                if not pile:
                    corps.append(f"<{balise}><li>")
                    pile.append((balise, num[1]))
                else:
                    corps.append("</li><li>")
            corps.append(texte)
            continue
        ferme_listes()
        if not texte:
            continue
        m = re.match(r"Heading(\d)$", style)
        if style == "Title" or (m and m.group(1) == "1" and not titre):
            titre = titre or html.unescape(re.sub("<[^>]+>", "", texte))
            corps.append(f"<h1>{texte}</h1>")
        elif m:
            n = min(int(m.group(1)) + (0 if titre else 1), 6)
            corps.append(f"<h{n}>{texte}</h{n}>")
        elif style == "Caption":
            corps.append(f'<p class="legende">{texte}</p>')
        else:
            corps.append(f"<p>{texte}</p>")
            if not resume and len(corps) > 2:
                resume = html.unescape(re.sub("<[^>]+>", "", texte))
    ferme_listes()
    return titre, resume[:300], "\n".join(corps)


PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titre}</title>
<style>
:root{{color-scheme:light dark;--fond:light-dark(#f7f7f9,#0e0e10);--surface:light-dark(#fff,#151518);--texte:light-dark(#18181b,#f4f4f5);
--doux:light-dark(#52525b,#8b8b94);--bord:light-dark(rgba(24,24,27,.1),rgba(255,255,255,.08));--accent:light-dark(#4f5bc4,#d4a373)}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--fond);color:var(--texte);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:860px;margin:0 auto;padding:28px max(16px,env(safe-area-inset-right)) 64px max(16px,env(safe-area-inset-left))}}
.origine{{font-size:13px;color:var(--doux);margin:0 0 18px}}
.origine a{{color:var(--accent)}}
h1{{font-size:clamp(26px,4vw,36px);line-height:1.15;margin:0 0 8px;letter-spacing:-.02em}}
h2{{font-size:22px;margin:32px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--bord)}}
h3,h4,h5,h6{{font-size:18px;margin:24px 0 8px}}
p,li{{max-width:72ch}}
a{{color:var(--accent)}}
code{{font:.92em ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--surface);border:1px solid var(--bord);padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}}
.tableau{{overflow-x:auto;margin:14px 0}}
table{{border-collapse:collapse;width:100%;font-size:15px;background:var(--surface)}}
th,td{{border:1px solid var(--bord);padding:8px 10px;text-align:left;vertical-align:top}}
th{{font-weight:650}}
img{{max-width:100%;height:auto;border-radius:10px;border:1px solid var(--bord);background:#fff}}
.legende{{font-size:14px;color:var(--doux);margin-top:4px}}
</style>
</head><body><main>
<p class="origine">Copie du document <a href="{source}" target="_blank" rel="noopener noreferrer">ouvert sur claude.ai ↗</a>, mise à jour le {maj}.</p>
{corps}
</main></body></html>
"""


# ---------------------------------------------------------------------
# Rangement
# ---------------------------------------------------------------------
def balises(source, maj, resume=""):
    b = f'<meta name="hub:source" content="{html.escape(source)}"><meta name="hub:maj" content="{html.escape(maj)}">'
    if resume:
        b += f'<meta name="claude:search" content="{html.escape(resume)}">'
    return b


def ajoute_en_tete(page: str, ajout: str) -> str:
    """Ajoute après <head> (ou tout au début), en retirant d'anciennes balises hub:."""
    page = re.sub(r'<meta name="hub:(source|maj)" content="[^"]*">', "", page)
    m = re.search(r"<head[^>]*>", page, re.I)
    return page[:m.end()] + ajout + page[m.end():] if m else ajout + page


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[3])
    ap.add_argument("fichier", type=Path)
    ap.add_argument("destination")
    ap.add_argument("--source", required=True, help="adresse de l'artefact sur claude.ai")
    ap.add_argument("--maj", required=True, help="date de mise à jour de l'artefact (AAAA-MM-JJ)")
    ap.add_argument("--titre", default="", help="titre, si le document n'en a pas")
    ap.add_argument("--vers", type=Path, help="écrire la page dans ce fichier, sans toucher à data/ (pour scripts/maj-perso.py)")
    a = ap.parse_args()

    parts = a.destination.split("/")
    if parts[0] not in ("perso", "revision") or not 3 <= len(parts) <= 4 or not all(NOM.match(p) for p in parts):
        sys.exit("Destination refusée : perso|revision/catégorie/[groupe/]nom (lettres, chiffres, - et _)")
    if not re.match(r"https://claude\.ai/", a.source):
        sys.exit("--source doit être une adresse https://claude.ai/…")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", a.maj):
        sys.exit("--maj doit être une date AAAA-MM-JJ")

    brut = a.fichier.read_bytes()
    est_html = brut.lstrip()[:15].lower().startswith((b"<!doctype", b"<html", b"<head", b"<meta", b"<title"))
    if est_html:
        page = brut.decode("utf-8", errors="replace")
        if "artifact-type/" in page:
            sys.exit("Ce fichier n'est que le lecteur de claude.ai (Docs, Design…) : exporte le contenu en Word.")
        page = ajoute_en_tete(page, balises(a.source, a.maj))
        genre = "page"
    else:
        titre, resume, corps = docx_en_html(lire_docx(a.fichier))
        titre = a.titre or titre or parts[-1]
        page = PAGE.format(titre=html.escape(titre), source=html.escape(a.source), maj=a.maj, corps=corps)
        page = ajoute_en_tete(page, balises(a.source, a.maj, resume))
        genre = "docs"

    if a.vers:
        a.vers.write_text(page, encoding="utf-8")
        print(genre)
        return
    dest = DATA / f"{a.destination}.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(page, encoding="utf-8")
    registre = json.loads(REGISTRE.read_text()) if REGISTRE.is_file() else {}
    registre[a.destination] = {"source": a.source, "maj": a.maj, "genre": genre}
    REGISTRE.write_text(json.dumps(dict(sorted(registre.items())), ensure_ascii=False, indent=1))
    print(f"Rangé ({genre}) : data/{a.destination}.html ({len(page) // 1024} Ko)")


if __name__ == "__main__":
    main()
