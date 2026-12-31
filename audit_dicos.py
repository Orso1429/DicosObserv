#!/usr/bin/env python3
"""Audit de cohérence de Export_Dicos_JSON.json (DicoSignes / DicoMaladies).

Lancez :  python3 audit_dicos.py [chemin_du_json]

Signale les classes d'erreurs habituelles (ex. « abcès rénal » saisi comme
signe et relié à tort comme descripteur d'« abcès anal ») :

  1. MALADIE_SAISIE_COMME_SIGNE : signe jamais utilisé comme descripteur,
     ressemblant à une maladie, sans maladie homonyme dans DicoMaladies.
     -> Correction : créer l'entrée DicoMaladies (modèle : « abcès hépatique »,
        descripteurs = clés existantes de DicoSignes uniquement), garder ou
        supprimer l'entrée DicoSignes selon la convention dual.
  2. LIEN_DESCRIPTEUR_SUSPECT : descripteur dont le nom ne diffère de la
     maladie que par le dernier mot (ex. « abcès anal » <- « abcès rénal »).
     -> À relire manuellement : supprimer le descripteur s'il est faux.
  3. DESCRIPTEUR_HORS_DicoSignes : descripteur sans entrée signe exacte,
     classé en : variante de casse/accents (renommer), nom de maladie
     (référence vers une maladie, pas un signe), ou inconnu.
  4. DOUBLONS : clés identiques à la normalisation près (casse/accents/espaces)
     dans un même dictionnaire.

Le JSON se réécrit sans perte de format avec :
  json.dumps(data, ensure_ascii=False, separators=(',', ':'))
"""

import json
import re
import sys
import unicodedata

RESERVED = {
    "ages", "cat", "caractéristiques spécifiques", "contexte", "définition",
    "document de référence", "h-f", "synonymes", "icone", "photo",
    "nb", "nb femme", "sexe",
}

DISEASE_PATTERN = re.compile(
    r"(syndrome|maladie|abcès|tumeur|cancer|infarctus|hémorragie|fracture|"
    r"luxation|infection|insuffisance|déficit|anévrisme|thrombose|embolie|"
    r"occlusion|sténose|nécrose|kyste|polype|adénome|carcinome|sarcome|"
    r"lymphome|leucémie|méningite|encéphalite|pneumonie|péritonite|arthrite|"
    r"endocardite|hépatite|néphrite|pyélo|cystite|urétrite|prostatite|"
    r"orchite|salpingite|sepsis|choc|fièvre)", re.I)

EVENT_SIGNS = {
    "accident sur la voie publique", "accouchement", "accouchement eutocique",
    "accouchement par césarienne", "accouchement prématuré", "accouchement voie basse",
    "agression", "cyanose déclenchée par le froid", "crise au bain ou à la douche",
    "crise convulsive atonique", "crise déclenchée par l’eau chaude",
    "crise stéréotypée avec :", "crises convulsives généralisées tonico-cloniques",
    "exposition accidentelle au sang", "fracture pathologique",
    "fractures après un traumatisme minime", "fractures récurrentes",
    "lipothymie", "luxations récurrentes des pouces", "malaise",
    "malaise postprandial", "perte de conscience", "piqûre avec une aiguille contaminée",
    "projection de sang sur une muqueuse", "rupture de kyste", "syncope",
    "syncope à l’effort", "traumatisme", "épistaxis spontanées récurrentes",
}

FOLLOW_UP_DISEASE = "pas d'évolutivité de la pathologie"
FOLLOW_UP_SIGNS = {
    "absence de nouveau signe", "bilan biologique stable", "imagerie stable", "poids stable",
}
STRUCTURAL_SIGNS = {
    "accouchement", "accouchement eutocique", "accouchement par césarienne",
    "accouchement prématuré", "accouchement voie basse", "crise stéréotypée avec :",
    "gestité/Parité", "saut de prise (médicamenteuse)",
}

SIGN_FIELDS = {
    "Caractéristiques spécifiques", "Catégorie", "Définition", "Ok signe principal",
    "Ok séance thérapeutique", "Ponctuel", "Synonymes",
}
DISEASE_FIELDS = {
    "Ages", "Caractéristiques spécifiques", "Contexte", "Définition", "H-F",
    "Nb", "Nb femme", "Synonymes",
}
DESCRIPTOR_FIELDS = {"% de présence", "Intensité", "Caractéristiques spécifiques", "Durée"}
NO_SYNONYM = "0"


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


RESERVED_NORMALIZED = {norm(value) for value in RESERVED}


def descripteurs(maladie_key, value):
    if not isinstance(value, dict):
        return []
    return [k for k, v in value.items()
            if k != maladie_key and norm(k) not in RESERVED_NORMALIZED and isinstance(v, dict)]


def main(path):
    data = json.load(open(path, encoding="utf-8"))
    signes = data["DicoSignes"]
    maladies = data["DicoMaladies"]
    signes_norm = {norm(s): s for s in signes}
    maladies_norm = {norm(m): m for m in maladies}

    ref = {}
    for mk, mv in maladies.items():
        for sk in descripteurs(mk, mv):
            ref.setdefault(sk, []).append(mk)

    print("== 1) Signes orphelins ressemblant à une maladie, SANS maladie homonyme")
    print("   (candidats « maladie saisie comme signe ») :")
    n = 0
    for s in sorted(signes):
        if s not in ref and DISEASE_PATTERN.search(s) and norm(s) not in maladies_norm:
            print(f"    {s!r}")
            n += 1
    print(f"   -> {n} candidat(s)")

    print()
    print("== 2) Descripteurs dont le nom ne diffère de la maladie que par le dernier mot")
    print("   (liens suspects, ex. abcès anal <- abcès rénal) :")
    n = 0
    for mk, mv in maladies.items():
        nm = norm(mk).split()
        for sk in descripteurs(mk, mv):
            ns = norm(sk).split()
            if ns != nm and len(ns) >= 2 and ns[:-1] == nm[:-1]:
                print(f"    maladie {mk!r} <- descripteur {sk!r}")
                n += 1
    print(f"   -> {n} lien(s) à relire")

    print()
    print("== 3) Descripteurs sans entrée DicoSignes exacte :")
    variantes, vers_maladie, inconnus = {}, {}, {}
    for sk, mks in sorted(ref.items()):
        if sk in signes:
            continue
        n = norm(sk)
        if n in signes_norm:
            variantes.setdefault(sk, set()).add(signes_norm[n])
        elif n in maladies_norm:
            vers_maladie.setdefault(sk, []).extend(mks)
        else:
            inconnus.setdefault(sk, []).extend(mks)
    print(f"   3a) variante de casse/accents d'un signe existant (à renommer) : {len(variantes)}")
    for k, v in list(variantes.items())[:20]:
        print(f"      {k!r} -> {sorted(v)}")
    print(f"   3b) noms de maladies utilisés comme descripteurs (pas de signe dédié) : {len(vers_maladie)}")
    print(f"   3c) totalement inconnus : {len(inconnus)}")
    for k, v in list(inconnus.items())[:20]:
        print(f"      {k!r} <- {v[:3]}")

    print()
    print("== 4) Doublons (normalisés casse/accents/espaces) dans chaque dictionnaire :")
    from collections import defaultdict
    for nom, dico in (("DicoSignes", signes), ("DicoMaladies", maladies)):
        groupes = defaultdict(list)
        for k in dico:
            groupes[norm(k)].append(k)
        dups = {n: v for n, v in groupes.items() if len(v) > 1}
        print(f"   {nom} : {len(dups)} doublon(s)")
        for n, v in list(dups.items())[:20]:
            print(f"      {v}")

    print()
    print("== 5) CAT commençant par un saut de ligne (ligne vide en tête dans TextBoxCAT) :")
    n = 0
    for mk, mv in maladies.items():
        cat = mv.get("CAT") if isinstance(mv, dict) else None
        if isinstance(cat, str) and cat.startswith("\n"):
            print(f"    {mk!r}")
            n += 1
    print(f"   -> {n} CAT à corriger (les puces gardent leur \\n, seul le \\n initial est en trop)")

    print()
    print("== 6) Clé \"Ok séance thérapeutique\" dans DicoSignes :")
    manquants, invalides = [], []
    for s, sv in signes.items():
        if "Ok séance thérapeutique" not in sv:
            manquants.append(s)
        elif sv["Ok séance thérapeutique"] not in (0, 1):
            invalides.append(s)
    for s in manquants:
        print(f"    manquante : {s!r}")
    for s in invalides:
        print(f"    valeur invalide ({signes[s]['Ok séance thérapeutique']!r}) : {s!r}")
    print(f"   -> {len(manquants)} manquante(s), {len(invalides)} invalide(s), "
          f"{sum(1 for sv in signes.values() if sv.get('Ok séance thérapeutique') == 1)} signe(s) à 1")

    errors, warnings = extended_audit(data, path)
    print()
    print(f"== 15) Bilan des contrôles étendus : {len(errors)} erreur(s), {len(warnings)} avertissement(s)")
    for message in errors[:30]:
        print(f"    {message}")
    if len(errors) > 30:
        print(f"    ... {len(errors) - 30} autre(s) erreur(s)")
    if errors:
        raise SystemExit(1)


def extended_audit(data, path):
    signes = data["DicoSignes"]
    maladies = data["DicoMaladies"]
    errors = []
    warnings = []

    def is_number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    def add_error(section, message):
        errors.append(f"[{section}] {message}")

    def add_warning(section, message):
        warnings.append(f"[{section}] {message}")

    def report(title, section, error_start, warning_start):
        new_errors = errors[error_start:]
        new_warnings = warnings[warning_start:]
        print()
        print(f"== {title}")
        print(f"   -> {len(new_errors)} erreur(s), {len(new_warnings)} avertissement(s)")
        for message in (new_errors + new_warnings)[:12]:
            print(f"    {message}")
        if len(new_errors) + len(new_warnings) > 12:
            print(f"    ... {len(new_errors) + len(new_warnings) - 12} autre(s) message(s)")

    section = 7
    error_start, warning_start = len(errors), len(warnings)
    for name, entry in signes.items():
        if not isinstance(entry, dict):
            add_error(section, f"signe {name!r} : fiche non objet")
            continue
        missing = SIGN_FIELDS - set(entry)
        if missing:
            add_error(section, f"signe {name!r} : champs manquants {sorted(missing)}")
        for field in ("Caractéristiques spécifiques", "Définition", "Synonymes"):
            if field in entry and not isinstance(entry[field], str):
                add_error(section, f"signe {name!r} : {field} doit être une chaîne")
        if isinstance(entry.get("Synonymes"), str) and not entry["Synonymes"].strip():
            add_error(section, f"signe {name!r} : Synonymes vide ; utiliser {NO_SYNONYM!r} pour absence de synonyme")
        category = entry.get("Catégorie")
        if type(category) is not int or not 1 <= category <= 6:
            add_error(section, f"signe {name!r} : Catégorie invalide {category!r}")
        punctual = entry.get("Ponctuel")
        if type(punctual) is not bool:
            add_error(section, f"signe {name!r} : Ponctuel doit être booléen")
        for field in ("Ok signe principal", "Ok séance thérapeutique"):
            value = entry.get(field)
            if type(value) is not int or value not in (0, 1):
                add_error(section, f"signe {name!r} : {field} invalide {value!r}")
        if category in (2, 3, 4, 5) and punctual is not True:
            add_error(section, f"signe {name!r} : Ponctuel=true attendu pour la catégorie {category}")
        if category == 6 and punctual is not False:
            add_error(section, f"signe {name!r} : Ponctuel=false attendu pour la catégorie 6")
        if category == 1 and type(punctual) is bool:
            if name in maladies and punctual is not True:
                add_error(section, f"signe {name!r} : Ponctuel=true attendu avec une maladie homonyme")
            elif name in EVENT_SIGNS and punctual is not True:
                add_error(section, f"signe {name!r} : Ponctuel=true attendu pour cet événement")
            elif name not in maladies and name not in EVENT_SIGNS and punctual:
                add_error(section, f"signe {name!r} : événement ponctuel non documenté")
    if signes.get("polyneutrophilie", {}).get("Ok signe principal") != 0:
        add_error(section, "polyneutrophilie : Ok signe principal=0 attendu")
    report("7) Métadonnées et règle Ponctuel de DicoSignes", section, error_start, warning_start)

    section = 8
    error_start, warning_start = len(errors), len(warnings)
    for name, entry in maladies.items():
        if not isinstance(entry, dict):
            add_error(section, f"maladie {name!r} : fiche non objet")
            continue
        missing = DISEASE_FIELDS - set(entry)
        if missing:
            add_error(section, f"maladie {name!r} : champs manquants {sorted(missing)}")
        for field in ("Caractéristiques spécifiques", "Contexte", "Définition", "Synonymes"):
            if field in entry and not isinstance(entry[field], str):
                add_error(section, f"maladie {name!r} : {field} doit être une chaîne")
        if isinstance(entry.get("Synonymes"), str) and not entry["Synonymes"].strip():
            add_error(section, f"maladie {name!r} : Synonymes vide ; utiliser {NO_SYNONYM!r} pour absence de synonyme")
        sex = entry.get("H-F")
        if type(sex) is not int or sex not in (0, 1, 2):
            add_error(section, f"maladie {name!r} : H-F invalide {sex!r}")
        ages = entry.get("Ages")
        if (not isinstance(ages, list) or len(ages) != 2
                or not all(is_number(value) and value >= 0 for value in ages)):
            add_error(section, f"maladie {name!r} : Ages invalide {ages!r}")
        count = entry.get("Nb")
        female_count = entry.get("Nb femme")
        if not is_number(count) or not 2 <= count <= 100:
            add_error(section, f"maladie {name!r} : Nb invalide {count!r}")
        if not is_number(female_count):
            add_error(section, f"maladie {name!r} : Nb femme invalide {female_count!r}")
        if is_number(count) and is_number(female_count):
            if not 0 <= female_count <= count:
                add_error(section, f"maladie {name!r} : Nb femme hors de [0, Nb]")
            if sex == 1 and female_count != 0:
                add_error(section, f"maladie {name!r} : H-F=1 impose Nb femme=0")
            if sex == 2 and female_count != count:
                add_error(section, f"maladie {name!r} : H-F=2 impose Nb femme=Nb")
    report("8) Métadonnées de DicoMaladies", section, error_start, warning_start)

    section = 9
    error_start, warning_start = len(errors), len(warnings)
    used_signs = set()
    association_count = 0
    for disease_name, entry in maladies.items():
        if not isinstance(entry, dict):
            continue
        descriptors = [(key, value) for key, value in entry.items() if norm(key) not in RESERVED_NORMALIZED]
        association_count += len(descriptors)
        if not 4 <= len(descriptors) <= 25:
            add_error(section, f"maladie {disease_name!r} : {len(descriptors)} descripteurs au lieu de 4–25")
        for sign_name, value in descriptors:
            if sign_name in signes:
                used_signs.add(sign_name)
            if sign_name not in signes and sign_name not in maladies:
                add_error(section, f"maladie {disease_name!r} : descripteur inconnu {sign_name!r}")
            if not isinstance(value, dict):
                add_error(section, f"maladie {disease_name!r} / {sign_name!r} : bloc non objet")
                continue
            missing = DESCRIPTOR_FIELDS - set(value)
            if missing:
                add_error(section, f"maladie {disease_name!r} / {sign_name!r} : champs manquants {sorted(missing)}")
            frequency = value.get("% de présence")
            if not is_number(frequency) or not 0 <= frequency <= 1:
                add_error(section, f"maladie {disease_name!r} / {sign_name!r} : pourcentage invalide {frequency!r}")
            for field in ("Intensité", "Caractéristiques spécifiques", "Durée"):
                if field in value and not isinstance(value[field], str):
                    add_error(section, f"maladie {disease_name!r} / {sign_name!r} : {field} doit être une chaîne")
            if sign_name in signes and signes[sign_name].get("Ok signe principal") == 0:
                allowed = ((sign_name == "polyneutrophilie" and disease_name == "leucémie myéloïde chronique")
                           or (disease_name == FOLLOW_UP_DISEASE and sign_name in FOLLOW_UP_SIGNS))
                if not allowed:
                    add_error(section, f"maladie {disease_name!r} : descripteur non évocateur {sign_name!r}")
    print()
    print(f"== 9) Descripteurs : {association_count} associations contrôlées")
    print(f"   -> {len(errors) - error_start} erreur(s), {len(warnings) - warning_start} avertissement(s)")
    for message in (errors[error_start:] + warnings[warning_start:])[:12]:
        print(f"    {message}")

    section = 10
    error_start, warning_start = len(errors), len(warnings)
    for name, entry in maladies.items():
        if not isinstance(entry, dict) or "CAT" not in entry:
            continue
        cat = entry["CAT"]
        if not isinstance(cat, str) or not cat.strip():
            add_error(section, f"maladie {name!r} : CAT vide ou non textuelle")
            continue
        lines = [line for line in cat.splitlines() if line.strip()]
        if not 2 <= len(lines) <= 4:
            add_error(section, f"maladie {name!r} : {len(lines)} puces au lieu de 2–4")
        if any(not line.lstrip().startswith("•") for line in lines):
            add_error(section, f"maladie {name!r} : chaque ligne CAT doit commencer par •")
        word_count = len([token for token in cat.split() if token != "•"])
        if word_count > 60:
            add_error(section, f"maladie {name!r} : CAT de {word_count} mots au lieu de 60 maximum")
    report("10) Conduite à tenir CAT", section, error_start, warning_start)

    section = 11
    error_start, warning_start = len(errors), len(warnings)
    for name, entry in maladies.items():
        if not isinstance(entry, dict) or "Document de référence" not in entry:
            continue
        url = entry["Document de référence"]
        if not isinstance(url, str) or not url.startswith("https://") or len(url) <= len("https://"):
            add_error(section, f"maladie {name!r} : URL invalide {url!r}")
            continue
        host = url.split("/")[2].lower()
        if any(search_engine in host for search_engine in ("qwant.", "google.", "bing.")):
            add_error(section, f"maladie {name!r} : un moteur de recherche n'est pas un document de référence")
        if "wikipedia.org" in host:
            add_warning(section, f"maladie {name!r} : source Wikipedia à remplacer par une référence médicale validée")
    report("11) Documents de référence HTTPS", section, error_start, warning_start)

    section = 12
    error_start, warning_start = len(errors), len(warnings)
    for label, mapping in (("signe", signes), ("maladie", maladies)):
        for name, entry in mapping.items():
            if not isinstance(entry, dict):
                continue
            definition = entry.get("Définition")
            if isinstance(definition, str) and not definition.strip():
                add_error(section, f"{label} {name!r} : définition vide")
            elif isinstance(definition, str) and len(definition.strip()) < 20:
                add_warning(section, f"{label} {name!r} : définition très courte")
    report("12) Définitions vides ou très courtes", section, error_start, warning_start)

    section = 13
    error_start, warning_start = len(errors), len(warnings)
    for label, mapping in (("DicoSignes", signes), ("DicoMaladies", maladies)):
        groups = {}
        for name in mapping:
            groups.setdefault(norm(name), []).append(name)
        for names in groups.values():
            if len(names) > 1:
                add_error(section, f"{label} : doublon normalisé {names}")
    raw = open(path, encoding="utf-8").read()
    expected = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if raw != expected:
        add_error(section, "le fichier JSON n'est pas dans le format minifié canonique")
    report("13) Doublons normalisés et JSON minifié", section, error_start, warning_start)

    section = 14
    unused = [name for name, entry in signes.items()
              if name not in used_signs and name not in maladies and name not in STRUCTURAL_SIGNS
              and entry.get("Catégorie") in (1, 2, 3, 4, 5)
              and entry.get("Ok signe principal") == 1]
    dual_unused = [name for name, entry in signes.items()
                   if name not in used_signs and name in maladies
                   and entry.get("Catégorie") in (1, 2, 3, 4, 5)
                   and entry.get("Ok signe principal") == 1]
    if unused:
        add_warning(section, f"{len(unused)} signes de catégories 1–5 ne sont utilisés par aucune maladie ; relire leur couverture")
    print()
    print("== 14) Couverture des signes par les maladies")
    print(f"   -> {len(unused)} signe(s) à relire (hors maladies homonymes, méta-champs, catégorie 6 et signes non évocateurs)")
    print(f"   -> {len(dual_unused)} signe(s) avec maladie homonyme sans auto-référence, optionnel")
    for name in unused[:15]:
        print(f"    {name!r}")
    if len(unused) > 15:
        print(f"    ... {len(unused) - 15} autre(s)")

    return errors, warnings


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "Export_Dicos_JSON.json")
