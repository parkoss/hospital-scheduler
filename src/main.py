# Autor: Marek Sedláček

import os
import sys

from coordinator import SchedulerCoordinator
from html_export import export_schedule_to_html


# najde vsechny json soubory ve slozce config a seradi je podle nazvu
def list_configs(config_dir="config"):
    if not os.path.isdir(config_dir):
        return []
    files = [f for f in os.listdir(config_dir) if f.endswith(".json")]
    return sorted(os.path.join(config_dir, f) for f in files)


# necha uzivatele vybrat jiny json bez nutnosti zasahovat do kodu
def choose_config(current_path):
    configs = list_configs()
    if not configs:
        print("Ve složce 'config/' nebyly nalezeny žádné JSON soubory.")
        return current_path

    print("\nDostupné konfigurace:")
    for i, path in enumerate(configs, start=1):
        print(f"  {i}. {path}")
    print("  (Enter = ponechat aktuální)")

    choice = input("Vyber číslo konfigurace: ").strip()
    if not choice:
        return current_path

    # osetreni aby program nespadl kdyz uzivatel zada misto cisla text nebo spatny index
    if choice.isdigit():
        index = int(choice) - 1
        if 0 <= index < len(configs):
            return configs[index]

    print("Neplatná volba.")
    return current_path


# bere kopii stavu z coordinatoru a vypise prehled celkoveho behu i jednotlivich procesu
def print_status(coordinator):
    status = coordinator.get_status()
    print("\n--- AKTUÁLNÍ STAV ---")
    print(f"Konfigurace : {coordinator.config_path}")
    print(f"Stav        : {status['state']} (režim: {status['mode'] or '-'})")
    print(f"Nalezeno    : {status['found']} řešení (uloženo ukázek: {status['saved_samples']})")
    print(f"Čas výpočtu : {status['elapsed']:.2f} s")
    if status["log_dir"]:
        print(f"Logy        : {status['log_dir']}")

    if status["errors"]:
        print("Chyby / neřešitelné podmínky:")
        for error in status["errors"]:
            print(f"  - {error}")

    if status["workers"]:
        print("\nVýpočetní procesy:")
        for wid, info in status["workers"].items():
            print(
                f"  Worker {wid}: stav={info['state']}, "
                f"úkolů={info['tasks']}, nalezeno={info['found']}, "
                f"aktuální={info['current_task']}"
            )
    print("---------------------")


def print_menu(config_path):
    print(f"\n=== Plánování směn ({config_path}) ===")
    print("1 / start   - Spustit generování")
    print("2 / status  - Zobrazit stav a činnost procesů")
    print("3 / pause   - Pozastavit generování")
    print("4 / resume  - Obnovit pozastavené generování")
    print("5 / restart - Restartovat výpočet (znovu načte JSON)")
    print("6 / export  - Exportovat rozpis do HTML pro lékaře")
    print("7 / config  - Změnit konfigurační soubor")
    print("8 / exit    - Ukončit aplikaci")


# pri startu se jen pripravi coordinator ale zadny vypocet se sam nespousti
def main():
    configs = list_configs()
    config_path = configs[0] if configs else "config/vo1.json"
    coordinator = SchedulerCoordinator(config_path)

    print("Aplikace je připravena. Po spuštění neběží žádný výpočet.")
    print_menu(config_path)

    try:
        while True:
            # strip a lower aby fungovaly prikazy i s mezerou nebo velkymi pismeny
            command = input("\nPříkaz> ").strip().lower()

            if command in ("1", "start"):
                if coordinator.start():
                    print("Výpočet spuštěn (nebo rovnou dokončen). Stav zjistíš příkazem 'status'.")
                else:
                    print("Výpočet se nepodařilo spustit:")
                    print_status(coordinator)

            elif command in ("2", "status"):
                print_status(coordinator)

            elif command in ("3", "pause"):
                if coordinator.pause():
                    print("Výpočet pozastaven.")
                else:
                    print("Výpočet teď neběží, není co pozastavit.")

            elif command in ("4", "resume"):
                if coordinator.resume():
                    print("Výpočet obnoven.")
                else:
                    print("Výpočet není pozastavený.")

            elif command in ("5", "restart"):
                if coordinator.restart():
                    print("Výpočet byl restartován se znovunačtenou konfigurací.")
                else:
                    print("Restart se nepodařil:")
                    print_status(coordinator)

            elif command in ("6", "export"):
                if not coordinator.solutions:
                    print("Zatím není uložené žádné řešení k exportu.")
                    continue
                index_text = input(
                    f"Které řešení exportovat? (1–{len(coordinator.solutions)}, Enter = 1): "
                ).strip()
                if not index_text:
                    index = 1
                elif index_text.isdigit() and 1 <= int(index_text) <= len(coordinator.solutions):
                    index = int(index_text)
                else:
                    print("Neplatné číslo řešení.")
                    continue

                # index - 1 protoze uzivatel vybira od 1 ale seznam v pythonu zacina na 0
                path = export_schedule_to_html(
                    coordinator.cfg,
                    coordinator.shifts,
                    coordinator.solutions[index - 1],
                    solution_index=index,
                )
                print(f"HTML rozpis uložen do: {path}")

            elif command in ("7", "config"):
                new_path = choose_config(config_path)
                if new_path != config_path:
                    # pred prepnutim na novy json nejdriv zastavi stary beh aby nezustaly viset procesy
                    coordinator.stop()
                    config_path = new_path
                    coordinator = SchedulerCoordinator(config_path)
                    print(f"Aktivní konfigurace změněna na: {config_path}")
                print_menu(config_path)

            elif command in ("8", "exit", "quit"):
                print("Ukončuji aplikaci a všechny výpočetní procesy...")
                coordinator.stop()
                break

            elif command in ("help", "menu", "?"):
                print_menu(config_path)

            else:
                print("Neznámý příkaz. Napiš 'help' pro zobrazení menu.")

    except KeyboardInterrupt:
        print("\nPřerušeno uživatelem, ukončuji procesy...")
        # kdyz uzivatel zmackne ctrl+c tak se stejne bezpecne ukonci vsechny workery
        coordinator.stop()



# na windows je to nutne kvuli multiprocessing aby se menu pri startu workeru nespustilo znovu
if __name__ == "__main__":
    # prida slozku src do sys.path aby importy fungovaly i pri spusteni z korene projektu
    src_dir = os.path.dirname(os.path.abspath(__file__))
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    main()
