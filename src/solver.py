# Autor: Marek Sedláček C4c

import itertools

from config_loader import get_day_type, is_allowed


# spocita kolik dni nebo noci za sebou lekar slouzil tesne pred aktualnim dnem
def count_streak_before(days_set, day):
    streak = 0
    while (day - 1 - streak) in days_set:
        streak += 1
    return streak


# z dosavadniho rozpisu posbira pocty smen, odpracovane dny a noci aby se nemuselo prochazet vse znovu
def collect_history(names, shifts, schedule):
    total = {n: 0 for n in names}
    worked = {n: set() for n in names}
    nights = {n: set() for n in names}
    week_days = {n: {} for n in names}

    for i, team in enumerate(schedule):
        day, s_type, _ = shifts[i]
        # cislo tydne od 1 (stejny vzorec pro odecitani jednicky jako v config_loader)
        week = (day - 1) // 7 + 1
        for n in team:
            total[n] += 1
            worked[n].add(day)
            if s_type == "night":
                nights[n].add(day)
            else:
                week_days[n][week] = week_days[n].get(week, 0) + 1

    return total, worked, nights, week_days


# kontroluje pravidla pro celou smenu najednou (kvalifikace, zakazane i nutne dvojice)
def team_ok(cfg, doc_map, day, team):
    # prevod na set zrychli kontrolu jestli je nekdo v tymu
    team_set = set(team)
    for qual, req in cfg["rules"]["min_qualifications"].items():
        if sum(qual in doc_map[n]["qualifications"] for n in team) < req:
            return False

    day_type = get_day_type(cfg, day)
    for pair in cfg["rules"]["forbidden_pairs"]:
        if pair["scope"] in ("all", day_type):
            if pair["doctors"][0] in team_set and pair["doctors"][1] in team_set:
                return False

    for n in team:
        partners = doc_map[n]["must_work_with_any"]
        # staci kdyz ma lekar aspon jednoho z povolenych partaku v tymu
        if partners and not any(p in team_set for p in partners):
            return False

    return True


# orizne slepou vetev kdyz uz lekar nema sanci stihnout min_shifts nebo tydenni minima
def minimums_possible(cfg, shifts, start, total, worked, week_days):
    left = shifts[start:]
    for doc in cfg["doctors"]:
        n = doc["name"]
        need = doc["min_shifts"] - total[n]
        if need > 0:
            # kdyz plati max jedna smena za den pocita jen unikatni dny ktere zbyva obsadit
            if cfg["rules"]["max_one_shift_per_day"]:
                possible = len({d for d, s, _ in left if d not in worked[n] and is_allowed(doc, d, s)})
            else:
                possible = sum(1 for d, s, _ in left if is_allowed(doc, d, s))
            if possible < need:
                return False

        # hlida jestli v kazdem tydnu jeste jde splnit minimum dennich smen
        min_w = doc["min_day_shifts_per_week"]
        if min_w > 0:
            total_weeks = (cfg["days"] - 1) // 7 + 1
            for w in range(1, total_weeks + 1):
                done = week_days[n].get(w, 0)
                if done < min_w:
                    rem = sum(
                        1 for d, s, _ in left
                        if s == "day" and (d - 1) // 7 + 1 == w and is_allowed(doc, d, "day")
                    )
                    if rem < min_w - done:
                        return False
    return True


# vrati vsechny platne tymy pro jednu smenu po vyfiltrovani lekaru podle pravidel
def valid_teams(cfg, doc_map, shifts, index, history):
    day, s_type, needed = shifts[index]
    rules = cfg["rules"]
    total, worked, nights, _ = history
    eligible = []

    for doc in cfg["doctors"]:
        n = doc["name"]
        if not is_allowed(doc, day, s_type):
            continue
        if rules["max_one_shift_per_day"] and day in worked[n]:
            continue
        if rules["no_day_after_night"] and s_type == "day" and (day - 1) in nights[n]:
            continue
        if doc["max_shifts"] is not None and total[n] >= doc["max_shifts"]:
            continue

        # vlastni limit u lekare prepise globalni pravidlo z jsonu
        max_d = doc["max_consecutive_days"] if doc["max_consecutive_days"] is not None else rules["max_consecutive_days"]
        if max_d is not None and day not in worked[n] and count_streak_before(worked[n], day) + 1 > max_d:
            continue

        if s_type == "night":
            max_n = doc["max_consecutive_nights"] if doc["max_consecutive_nights"] is not None else rules["max_consecutive_nights"]
            if max_n is not None and count_streak_before(nights[n], day) + 1 > max_n:
                continue

        eligible.append(n)

    # preferovani a mene vytizeni lekari se zkusi driv
    eligible.sort(key=lambda n: (0 if doc_map[n]["preferred_shift"] == s_type else 1, total[n], n))

    # combinations bere kazdy tym jen jednou bez poradi takze se neduplikuji stejne sestavy
    return [tuple(sorted(t)) for t in itertools.combinations(eligible, needed) if team_ok(cfg, doc_map, day, t)]


# vytvori unikatni zacatky rozpisu pro rozdeleni prace mezi procesy
def generate_prefixes(cfg, shifts, target=16, max_depth=3):
    doc_map = {d["name"]: d for d in cfg["doctors"]}
    names = list(doc_map)
    prefixes = [[]]

    for i in range(min(len(shifts), max_depth)):
        if len(prefixes) >= target:
            break
        next_list = []
        for p in prefixes:
            hist = collect_history(names, shifts, p)
            for t in valid_teams(cfg, doc_map, shifts, i, hist):
                next_list.append(p + [t])
        # pojistka proti prilis velkemu poctu prefixu ktery by jen spomaloval start
        if not next_list or len(next_list) > 2000:
            break
        prefixes = next_list

    return prefixes


# prohleda vsechny moznosti od zadaneho prefixu pomoci backtrackingu
def solve_from_prefix(cfg, shifts, prefix, on_solution=None, should_stop=None):
    doc_map = {d["name"]: d for d in cfg["doctors"]}
    names = list(doc_map)
    schedule = list(prefix)
    found = 0

    def backtrack(i):
        # nonlocal je tu proto aby vnitrni funkce mohla menit pocitadlo found z vnejsi funkce
        nonlocal found
        if should_stop and should_stop():
            return

        hist = collect_history(names, shifts, schedule)
        if not minimums_possible(cfg, shifts, i, hist[0], hist[1], hist[3]):
            return

        if i == len(shifts):
            found += 1
            if on_solution:
                # posila kopii schedule protoze se puvodni seznam dal meni pomoci append a pop
                on_solution(list(schedule))
            return

        for team in valid_teams(cfg, doc_map, shifts, i, hist):
            schedule.append(team)
            backtrack(i + 1)
            # pop vrati stav zpet po dokonceni vetve aby sel vyzkouset dalsi tym
            schedule.pop()

    backtrack(len(prefix))
    return found
