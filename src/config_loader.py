# Autor: Marek Sedláček C4c

import json

# nacte json a doplni vychozi hodnoty pro nepovina pole aby se pozdeji nemuselo resit jestli nejake chybi
def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    cfg.setdefault("name", "Bez názvu")
    cfg.setdefault("start_weekday", 1)
    cfg.setdefault("limit", None)
    cfg.setdefault("timeout_seconds", None)

    # zakladni kontrola at to nespadne nekde uprostred vypoctu na nesmyslnem zadani
    if cfg["mode"] not in ("ALL", "LIMIT", "TIMEOUT"):
        raise ValueError("Pole 'mode' musí být ALL, LIMIT nebo TIMEOUT.")
    if cfg["workers"] < 1 or cfg["days"] < 1 or not cfg["doctors"]:
        raise ValueError("workers >= 1, days >= 1 a doctors nesmí být prázdné.")

    # doplni vychozi pravidla kdyz v jsonu sekce rules vubec neni
    rules = cfg.setdefault("rules", {})
    rules.setdefault("max_one_shift_per_day", True)
    rules.setdefault("no_day_after_night", False)
    rules.setdefault("min_qualifications", {})
    rules.setdefault("forbidden_pairs", [])
    rules.setdefault("max_consecutive_days", None)
    rules.setdefault("max_consecutive_nights", None)
    for pair in rules["forbidden_pairs"]:
        pair.setdefault("scope", "all")

    # doplni vychozi hodnoty i u kazdeho lekare takze v jsonu staci napsat jen jmeno
    for doc in cfg["doctors"]:
        doc.setdefault("qualifications", [])
        doc.setdefault("unavailable_days", [])
        doc.setdefault("allowed_shifts", ["day", "night"])
        doc.setdefault("shift_restrictions", [])
        doc.setdefault("min_shifts", 0)
        doc.setdefault("max_shifts", None)
        doc.setdefault("max_consecutive_days", None)
        doc.setdefault("max_consecutive_nights", None)
        doc.setdefault("min_day_shifts_per_week", 0)
        doc.setdefault("must_work_with_any", [])
        doc.setdefault("preferred_shift", None)

    return cfg


# prevede cislo dne na weekday nebo weekend podle zacatku tydne (1 je po, 7 je ne)
def get_day_type(cfg, day):
    # odecita se jednicka protoze dny jedou od 1 ale modulo pocita od 0
    weekday = (cfg["start_weekday"] - 1 + (day - 1)) % 7 + 1
    return "weekend" if weekday >= 6 else "weekday"


# udela seznam vsech smen k obsazeni a ty s kapacitou 0 rovnou preskoci
def build_shifts(cfg):
    shifts = []
    for day in range(1, cfg["days"] + 1):
        cap = cfg["capacity"][get_day_type(cfg, day)]
        for shift_type in ("day", "night"):
            if cap[shift_type] > 0:
                shifts.append((day, shift_type, cap[shift_type]))
    return shifts


# jedna spolecna funkce na dostupnost aby se pravidla nerozesla mezi check_feasibility a solverem
def is_allowed(doc, day, shift_type):
    if day in doc["unavailable_days"] or shift_type not in doc["allowed_shifts"]:
        return False
    # kontrola docasneho omezeni treba jen na prvni dva tydny
    for r in doc["shift_restrictions"]:
        if r["from_day"] <= day <= r["to_day"] and shift_type not in r["allowed_shifts"]:
            return False
    return True


# rychla kontrola pred startem procesu at se zbytecne nespousteji workery u neresitelnych zadani
def check_feasibility(cfg):
    errors = []
    docs = cfg["doctors"]
    for day in range(1, cfg["days"] + 1):
        cap = cfg["capacity"][get_day_type(cfg, day)]
        avail_day = [d for d in docs if is_allowed(d, day, "day")]
        avail_night = [d for d in docs if is_allowed(d, day, "night")]
        if len(avail_day) < cap["day"]:
            errors.append(f"Den {day}: málo lékařů na denní ({len(avail_day)}/{cap['day']}).")
        if len(avail_night) < cap["night"]:
            errors.append(f"Den {day}: málo lékařů na noční ({len(avail_night)}/{cap['night']}).")
        if cfg["rules"]["max_one_shift_per_day"]:
            # set odstrani duplicity kdyz muze stejny lekar na denni i nocni aby se nepocital dvakrat
            avail_all = {d["name"] for d in avail_day + avail_night}
            need = cap["day"] + cap["night"]
            if len(avail_all) < need:
                errors.append(f"Den {day}: málo lékařů celkem ({len(avail_all)}/{need}).")
        # hlida jestli ma kazda smena dost lidi s pozadovanou kvalifikaci
        for qual, req in cfg["rules"]["min_qualifications"].items():
            if cap["day"] > 0 and sum(qual in d["qualifications"] for d in avail_day) < req:
                errors.append(f"Den {day} (denní): chybí kvalifikace '{qual}'.")
            if cap["night"] > 0 and sum(qual in d["qualifications"] for d in avail_night) < req:
                errors.append(f"Den {day} (noční): chybí kvalifikace '{qual}'.")
    return errors
