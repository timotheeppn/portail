#!/usr/bin/env python3
"""
=======================================================================
exports-docs.py — RÉCUPÈRE LES EXPORTS WORD DU CONNECTEUR CLAUDE DOCS
-----------------------------------------------------------------------
Quand Claude exporte un document Docs en Word (outil « export » du
connecteur Claude Docs, format docx), le fichier arrive en base64 dans
le résultat de l'outil : soit dans le journal de la session Claude Code
(~/.claude/projects/<projet>/<session>.jsonl), soit, s'il est gros, dans
un fichier à part (<session>/tool-results/…export….txt).

Ce script retrouve ces exports, sans rien recopier à la main, et écrit
un .docx par artefact : <sortie>/<id de l'artefact>.docx (le dernier
export l'emporte).

  python3 scripts/exports-docs.py <dossier de sortie> [--session <fichier.jsonl>]

Sans --session : la session la plus récente (tous projets confondus) qui
contient des exports, parmi les 5 dernières modifiées : celle qui tourne.
=======================================================================
"""
import argparse
import base64
import json
import re
import sys
from pathlib import Path

PROJETS = Path.home() / ".claude" / "projects"


def exports_dans(texte: str):
    """Tous les objets JSON d'export docx trouvés dans un texte."""
    for m in re.finditer(r'\{"verdict":"allow"', texte):
        try:
            obj, _ = json.JSONDecoder().raw_decode(texte, m.start())
        except ValueError:
            continue
        d = obj.get("data") or {}
        url = (obj.get("frame") or {}).get("url", "")
        if d.get("format") == "docx" and d.get("bytes_b64") and url:
            yield url.rstrip("/").rsplit("/", 1)[-1], base64.b64decode(d["bytes_b64"])


def textes_de(session: Path):
    """Le journal (résultats d'outils, chaînes JSON décodées) et les fichiers à part."""
    for ligne in session.read_text(errors="replace").splitlines():
        if '"bytes_b64' not in ligne:
            continue
        try:
            entree = json.loads(ligne)
        except ValueError:
            continue
        pile = [entree]
        while pile:                                  # parcourt toutes les chaînes du message
            x = pile.pop()
            if isinstance(x, dict):
                pile.extend(x.values())
            elif isinstance(x, list):
                pile.extend(x)
            elif isinstance(x, str) and "bytes_b64" in x:
                yield x
    resultats = session.with_suffix("") / "tool-results"
    for f in sorted(resultats.glob("*export*.txt")) if resultats.is_dir() else []:
        yield f.read_text(errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sortie", type=Path)
    ap.add_argument("--session", type=Path)
    a = ap.parse_args()
    sessions = [a.session] if a.session else sorted(
        PROJETS.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
    trouves = {}
    for session in sessions:
        for texte in textes_de(session):
            for ident, octets in exports_dans(texte):
                if octets[:2] == b"PK":              # un vrai .docx (zip)
                    trouves[ident] = octets
        if trouves:
            break
    if not trouves:
        sys.exit("Aucun export Word trouvé dans les dernières sessions")
    a.sortie.mkdir(parents=True, exist_ok=True)
    for ident, octets in trouves.items():
        (a.sortie / f"{ident}.docx").write_bytes(octets)
    print(f"{len(trouves)} export(s) Word écrit(s) dans {a.sortie}")
    for ident in sorted(trouves):
        print(f"  {ident}.docx ({len(trouves[ident]) // 1024} Ko)")


if __name__ == "__main__":
    main()
