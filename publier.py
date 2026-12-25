#!/usr/bin/env python3
"""Vérifie l'actu du jour, l'ajoute au dépôt et l'envoie sur GitHub.

Usage : python3 publier.py brouillon.json [--essai]
--essai vérifie le fichier sans rien écrire.
"""
import datetime
import json
import pathlib
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ICI = pathlib.Path(__file__).resolve().parent
REGIONS = {"Europe", "Afrique", "Asie", "Amériques", "Moyen-Orient", "Océanie", "Monde"}
LIMITES = {"titre": 140, "lieu": 120, "faits": 1200, "analyse": 1600}
JOURS_GARDES = 30


def verifier(actu, aujourdhui):
    """La liste des problèmes, vide si le fichier est bon."""
    if not isinstance(actu, dict):
        return ["le fichier doit contenir un objet"]
    pb = []
    if set(actu) != {"version", "date", "evenements"}:
        pb.append("champs attendus : version, date, evenements")
    if actu.get("version") != 1:
        pb.append("version doit valoir 1")
    if actu.get("date") != aujourdhui:
        pb.append(f"date doit valoir {aujourdhui}, reçu {actu.get('date')!r}")
    evenements = actu.get("evenements")
    if not isinstance(evenements, list) or len(evenements) != 5:
        return pb + ["il faut exactement 5 événements"]
    for n, e in enumerate(evenements, 1):
        if not isinstance(e, dict):
            pb.append(f"événement {n} : objet attendu")
            continue
        attendus = {"titre", "region", "lieu", "faits", "analyse", "chapitre", "source"}
        if set(e) != attendus:
            pb.append(f"événement {n} : champs attendus {sorted(attendus)}")
        for champ, maxi in LIMITES.items():
            v = e.get(champ)
            if not isinstance(v, str) or not v.strip():
                pb.append(f"événement {n} : {champ} vide")
            elif len(v) > maxi:
                pb.append(f"événement {n} : {champ} dépasse {maxi} caractères")
            elif re.search(r"<[a-zA-Z/!]", v):
                pb.append(f"événement {n} : pas de HTML dans {champ}")
        if e.get("region") not in REGIONS:
            pb.append(f"événement {n} : region doit être dans {sorted(REGIONS)}")
        c = e.get("chapitre")
        if c is not None and (not isinstance(c, str) or not c.strip() or len(c) > 160):
            pb.append(f"événement {n} : chapitre doit être un texte court ou null")
        s = e.get("source")
        if not isinstance(s, dict) or set(s) != {"nom", "lien"}:
            pb.append(f"événement {n} : source doit avoir nom et lien")
            continue
        if not isinstance(s["nom"], str) or not s["nom"].strip():
            pb.append(f"événement {n} : nom de la source vide")
        try:
            u = urlsplit(s["lien"])
            bon = u.scheme == "https" and bool(u.hostname) and not re.search(r"\s", s["lien"])
        except (TypeError, ValueError, AttributeError):
            bon = False
        if not bon:
            pb.append(f"événement {n} : le lien doit commencer par https://")
    return pb


def ecrire(chemin, contenu):
    chemin.write_text(json.dumps(contenu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def refaire_index():
    jours = sorted((p.stem for p in ICI.glob("????-??-??.json")), reverse=True)
    ecrire(ICI / "index.json", {"version": 1, "jours": jours[:JOURS_GARDES]})


def git(*args, stop=True):
    r = subprocess.run(["git", "-C", str(ICI), *args], capture_output=True, text=True)
    if stop and r.returncode:
        sys.exit(f"git {args[0]} a échoué :\n{r.stderr.strip()}")
    return r


def main():
    args = [a for a in sys.argv[1:] if a != "--essai"]
    if len(args) != 1:
        sys.exit(__doc__)
    try:
        actu = json.loads(pathlib.Path(args[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"Fichier illisible : {e}")
    aujourdhui = datetime.datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()
    problemes = verifier(actu, aujourdhui)
    if problemes:
        sys.exit("Refusé :\n- " + "\n- ".join(problemes))
    if "--essai" in sys.argv:
        print("Fichier valable. Rien n'a été écrit.")
        return
    ecrire(ICI / f"{aujourdhui}.json", actu)
    refaire_index()
    git("add", "--", f"{aujourdhui}.json", "index.json")
    if git("diff", "--cached", "--quiet", stop=False).returncode == 0:
        print("Déjà en ligne, rien à changer.")
        return
    git("commit", "-m", f"Actu du {aujourdhui}")
    for attente in (0, 3, 10):
        time.sleep(attente)
        r = git("push", "origin", "HEAD:main", stop=False)
        if r.returncode == 0:
            print(f"En ligne : {aujourdhui}.json")
            return
    sys.exit(f"Envoi refusé :\n{r.stderr.strip()}")


if __name__ == "__main__":
    main()
