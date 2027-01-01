# Autor: Marek Sedláček

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from config_loader import build_shifts, check_feasibility, load_config
from html_export import export_schedule_to_html
from solver import solve_from_prefix


def find_solutions(filename, limit=None):
    cfg = load_config(os.path.join(ROOT, "config", filename))
    assert check_feasibility(cfg) == [], f"{filename} má nečekanou chybu"
    shifts = build_shifts(cfg)
    solutions = []
    stop = (lambda: len(solutions) >= limit) if limit else None
    solve_from_prefix(cfg, shifts, [], solutions.append, stop)
    return cfg, shifts, solutions


def test_vo1():
    _, _, solutions = find_solutions("vo1.json")
    assert len(solutions) == 4


def test_r5x():
    cfg = load_config(os.path.join(ROOT, "config", "r5x.json"))
    errors = check_feasibility(cfg)
    assert any("Den 5" in err for err in errors)


def test_vu3():
    _, shifts, solutions = find_solutions("vu3.json", limit=10)
    assert len(solutions) == 10
    surgeons = {"Adam", "Barbora", "Cyril", "Gabriela"}
    gabriela_nights = set()

    for idx, (day, shift_type, needed) in enumerate(shifts):
        team = set(solutions[0][idx])
        assert len(team) == needed
        assert any(name in surgeons for name in team)
        assert not {"Barbora", "Cyril"}.issubset(team)
        if "David" in team:
            assert "Adam" in team or "Gabriela" in team
        if "Hana" in team:
            assert shift_type == "day"
        if "Filip" in team:
            assert day not in (6, 7)
        if "Eva" in team:
            assert day not in (2, 4)
        if shift_type == "night" and "Gabriela" in team:
            assert (day - 1) not in gabriela_nights
            gabriela_nights.add(day)


def test_o4v():
    _, shifts, solutions = find_solutions("o4v.json", limit=1)
    assert len(solutions) == 1
    counts = {}
    gabriela_days = set()
    hana_weeks = set()

    for idx, (day, shift_type, needed) in enumerate(shifts):
        team = set(solutions[0][idx])
        assert len(team) == needed
        for name in team:
            counts[name] = counts.get(name, 0) + 1
        if 8 <= day <= 14:
            assert "Adam" not in team
        if day in (1, 8, 15):
            assert "Barbora" not in team
        if day <= 14 and shift_type == "night":
            assert "Cyril" not in team
        if (day - 1) % 7 + 1 <= 5:  # všední den
            assert not {"Eva", "Filip"}.issubset(team)
        if "Gabriela" in team:
            gabriela_days.add(day)
        if shift_type == "day" and "Hana" in team:
            hana_weeks.add((day - 1) // 7 + 1)

    assert counts.get("David", 0) <= 8
    for d in gabriela_days:
        assert not {d + 1, d + 2, d + 3}.issubset(gabriela_days)
    assert hana_weeks == {1, 2, 3, 4}


def test_html_export():
    cfg, shifts, solutions = find_solutions("vo1.json", limit=1)
    with tempfile.TemporaryDirectory() as tmp:
        path = export_schedule_to_html(cfg, shifts, solutions[0], output_dir=tmp)
        with open(path, "r", encoding="utf-8") as f:
            html_text = f.read()
        assert "VO1" in html_text and "Adam" in html_text and "Barbora" in html_text


if __name__ == "__main__":
    for test in (test_vo1, test_r5x, test_vu3, test_o4v, test_html_export):
        test()
        print(f"OK: {test.__name__}")
    print("Všechny testy prošly.")
