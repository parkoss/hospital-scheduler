# Autor: Marek Sedláček

from datetime import datetime
import html
import os

WEEKDAYS = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"]


# prevede cislo dne na text se dnem v tydnu (odecte se 1 protoze indexy jedou od 0)
def get_day_label(cfg, day):
    weekday_index = (cfg["start_weekday"] - 1 + (day - 1)) % 7
    return f"Den {day} ({WEEKDAYS[weekday_index]})"


def export_schedule_to_html(cfg, shifts, schedule, output_dir="output", solution_index=1):
    # vytvori slozku kdyz neexistuje a prida cas do nazvu aby se stare exporty neprepsaly
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(output_dir, f"rozpis_{timestamp}_reseni_{solution_index}.html")

    # seskupi smeny podle dne aby mel kazdy den v tabulce jeden radek
    by_day = {}
    for index, (day, shift_type, _) in enumerate(shifts):
        if day not in by_day:
            by_day[day] = {"day": [], "night": []}
        by_day[day][shift_type] = list(schedule[index])

    # pripravi pocitadla pro kazdeho lekare pred pruchodem smen
    summary = {}
    for doc in cfg["doctors"]:
        summary[doc["name"]] = {
            "day": 0,
            "night": 0,
            "preferred": doc.get("preferred_shift"),
            "pref_ok": 0,
            "pref_total": 0,
        }

    # napocita kolik ma kdo dennich a nocnich smen a kolikrat vysla preference
    for index, (_, shift_type, _) in enumerate(shifts):
        for name in schedule[index]:
            summary[name][shift_type] += 1
            if summary[name]["preferred"] is not None:
                summary[name]["pref_total"] += 1
                if summary[name]["preferred"] == shift_type:
                    summary[name]["pref_ok"] += 1

    rows_html = []
    for day in range(1, cfg["days"] + 1):
        day_shifts = by_day.get(day, {"day": [], "night": []})
        # html.escape osetri specialni znaky ve jmenech aby nerozbily html tabulku
        day_names = html.escape(", ".join(day_shifts["day"]) or "-")
        night_names = html.escape(", ".join(day_shifts["night"]) or "-")
        rows_html.append(
            f"<tr>"
            f"<td>{html.escape(get_day_label(cfg, day))}</td>"
            f"<td class='day'>{day_names}</td>"
            f"<td class='night'>{night_names}</td>"
            f"</tr>"
        )

    # druha tabulka ukazuje ferovost rozpisu a jak casto vysla preference
    summary_rows_html = []
    for name, stats in summary.items():
        total = stats["day"] + stats["night"]
        if stats["preferred"] == "day":
            pref_text = f"Denní ({stats['pref_ok']}/{stats['pref_total']})"
        elif stats["preferred"] == "night":
            pref_text = f"Noční ({stats['pref_ok']}/{stats['pref_total']})"
        else:
            pref_text = "-"

        summary_rows_html.append(
            f"<tr>"
            f"<td>{html.escape(name)}</td>"
            f"<td>{stats['day']}</td>"
            f"<td>{stats['night']}</td>"
            f"<td><strong>{total}</strong></td>"
            f"<td>{html.escape(pref_text)}</td>"
            f"</tr>"
        )

    title = html.escape(cfg["name"])
    # ve style jsou zdvojene zavorky kvuli f-stringu a media print drzi barvy i pri tisku
    page_html = f"""<!DOCTYPE html>
<html lang="cs">
<head>
  <meta charset="UTF-8">
  <title>Rozpis směn – {title}</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; color: #222; }}
    h1, h2 {{ margin-bottom: 8px; }}
    table {{ border-collapse: collapse; width: 100%; max-width: 780px; margin-bottom: 24px; }}
    th, td {{ border: 1px solid #bbb; padding: 8px 10px; text-align: left; }}
    th {{ background: #f0f0f0; }}
    td.day {{ background: #fff8dc; }}
    td.night {{ background: #e8f0fe; }}
    @media print {{
      body {{ margin: 0; }}
      td.day, td.night {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    }}
  </style>
</head>
<body>
  <h1>Rozpis směn: {title}</h1>
  <p>Řešení č. {solution_index} | Vygenerováno: {datetime.now():%d.%m.%Y %H:%M:%S}</p>

  <h2>Rozpis podle dnů</h2>
  <table>
    <thead>
      <tr><th>Den</th><th>Denní směna (12 h)</th><th>Noční směna (12 h)</th></tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>

  <h2>Souhrn na lékaře</h2>
  <table>
    <thead>
      <tr><th>Lékař</th><th>Denní</th><th>Noční</th><th>Celkem</th><th>Splněná preference</th></tr>
    </thead>
    <tbody>
      {"".join(summary_rows_html)}
    </tbody>
  </table>
</body>
</html>
"""

    # zapise vygenerovanou stranku v utf-8 aby se nerozbila cestina
    with open(file_path, "w", encoding="utf-8") as file:
        file.write(page_html)

    return file_path
