# Autor: Marek Sedláček

from datetime import datetime
import multiprocessing as mp
import os
import queue
import threading
import time

from config_loader import build_shifts, check_feasibility, load_config
from solver import generate_prefixes, solve_from_prefix
MAX_SAVED_SOLUTIONS = 50


def write_log(log_path, message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_path, "a", encoding="utf-8") as log_file:
        log_file.write(f"[{timestamp}] {message}\n")
        log_file.flush()


def send_worker_status(result_queue, worker_id, state, stats):
    result_queue.put({
        "type": "status",
        "worker_id": worker_id,
        "state": state,
        "tasks": stats["tasks"],
        "found": stats["found"],
        "current_task": stats["current_task"],
    })


def should_stop_worker(worker_id, result_queue, log_path, stats, stop_event, run_event):
    if stop_event.is_set():
        return True

    if not run_event.is_set():
        send_worker_status(result_queue, worker_id, "paused", stats)
        write_log(log_path, "Výpočet pozastaven")

        while not run_event.is_set() and not stop_event.is_set():
            run_event.wait(0.1)

        if stop_event.is_set():
            return True

        send_worker_status(result_queue, worker_id, "running", stats)
        write_log(log_path, "Výpočet obnoven")

    return False


def handle_solution_found(
    schedule, worker_id, mode, limit, result_queue,
    log_path, stats, stop_event, shared_found,
):
    if mode == "LIMIT":
        with shared_found.get_lock():
            if shared_found.value >= limit:
                stop_event.set()
                return
            shared_found.value += 1
            reached_limit = shared_found.value >= limit

        if reached_limit:
            write_log(log_path, f"Dosažen limit {limit} řešení")
            stop_event.set()

    stats["found"] += 1

    if stats["sent"] < MAX_SAVED_SOLUTIONS:
        stats["sent"] += 1
        result_queue.put({
            "type": "solution",
            "worker_id": worker_id,
            "schedule": schedule,
        })

    if mode != "LIMIT" and stats["found"] % 100 == 0:
        send_worker_status(result_queue, worker_id, "running", stats)


def worker_process(
    worker_id, cfg, shifts, task_queue, result_queue,
    stop_event, run_event, shared_found, log_dir,
):
    log_path = os.path.join(log_dir, f"worker_{worker_id}.log")
    mode = cfg["mode"]
    limit = cfg["limit"]
    stats = {
        "tasks": 0,
        "found": 0,
        "sent": 0,
        "current_task": "-",
    }

    def should_stop():
        return should_stop_worker(
            worker_id, result_queue, log_path, stats, stop_event, run_event
        )

    def on_solution(schedule):
        handle_solution_found(
            schedule, worker_id, mode, limit, result_queue,
            log_path, stats, stop_event, shared_found,
        )

    write_log(log_path, f"Worker {worker_id} spuštěn (PID {os.getpid()})")
    send_worker_status(result_queue, worker_id, "idle", stats)

    try:
        while not should_stop():
            try:
                prefix = task_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if prefix is None:
                break

            if prefix:
                stats["current_task"] = str(prefix)[:50]
            else:
                stats["current_task"] = "[]"

            send_worker_status(result_queue, worker_id, "running", stats)
            write_log(log_path, f"Start úkolu #{stats['tasks'] + 1}: {stats['current_task']}")

            found_in_task = solve_from_prefix(
                cfg, shifts, prefix, on_solution, should_stop
            )

            stats["tasks"] += 1
            write_log(log_path, f"Úkol #{stats['tasks']} hotov (nalezeno {found_in_task})")
            send_worker_status(result_queue, worker_id, "idle", stats)

    except Exception as error:
        write_log(log_path, f"CHYBA: {error}")
        send_worker_status(result_queue, worker_id, "error", stats)
    else:
        if stop_event.is_set():
            final_state = "stopped"
        else:
            final_state = "finished"
        write_log(log_path, f"Konec ({final_state}), celkem nalezeno {stats['found']}")
        send_worker_status(result_queue, worker_id, final_state, stats)


class SchedulerCoordinator:
    def __init__(self, config_path, logs_root="logs"):
        self.config_path = config_path
        self.logs_root = logs_root
        self.lock = threading.Lock()
        self._reset()

    def _reset(self):
        self.cfg = None
        self.shifts = []
        self.state = "idle"
        self.errors = []
        self.solutions = []
        self.worker_status = {}
        self.processes = []
        self.monitor_thread = None
        self.stop_event = None
        self.run_event = None
        self.shared_found = None
        self.result_queue = None
        self.log_dir = None
        self.start_time = None
        self.pause_start = None
        self.end_time = None
        self.paused_total = 0.0

    def _log(self, message):
        if self.log_dir is not None:
            log_path = os.path.join(self.log_dir, "coordinator.log")
            write_log(log_path, message)

    def start(self):
        if self.state in ("running", "paused"):
            return False

        self._reset()
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.log_dir = os.path.join(self.logs_root, f"run_{run_id}")
        os.makedirs(self.log_dir, exist_ok=True)

        try:
            self.cfg = load_config(self.config_path)
        except (OSError, ValueError, KeyError) as error:
            self.errors = [f"Chyba konfigurace: {error}"]
            self.state = "invalid"
            self._log(self.errors[0])
            return False

        self.errors = check_feasibility(self.cfg)
        if self.errors:
            self.state = "invalid"
            for error in self.errors:
                self._log(f"Neřešitelné: {error}")
            return False

        self.shifts = build_shifts(self.cfg)
        target_tasks = self.cfg["workers"] * 4
        prefixes = generate_prefixes(self.cfg, self.shifts, target=target_tasks)
        self.start_time = time.time()

        if not prefixes:
            self.end_time = self.start_time
            self.state = "finished"
            self._log("0 řešení (žádný platný začátek rozpisu)")
            return True

        worker_count = min(self.cfg["workers"], len(prefixes))
        self.stop_event = mp.Event()
        self.run_event = mp.Event()
        self.run_event.set()
        self.shared_found = mp.Value("i", 0)
        task_queue = mp.Queue()
        self.result_queue = mp.Queue()

        for prefix in prefixes:
            task_queue.put(prefix)
        for _ in range(worker_count):
            task_queue.put(None)

        self.state = "running"
        self._log(
            f"Start '{self.cfg['name']}' | režim={self.cfg['mode']} | "
            f"procesů={worker_count} | úkolů={len(prefixes)}"
        )

        for worker_id in range(1, worker_count + 1):
            self.worker_status[worker_id] = {
                "state": "starting",
                "tasks": 0,
                "found": 0,
                "current_task": "-",
            }
            process = mp.Process(
                target=worker_process,
                args=(
                    worker_id, self.cfg, self.shifts, task_queue, self.result_queue,
                    self.stop_event, self.run_event, self.shared_found, self.log_dir,
                ),
            )
            process.start()
            self.processes.append(process)

        self.monitor_thread = threading.Thread(target=self._monitor_workers, daemon=True)
        self.monitor_thread.start()
        return True

    def _read_messages(self):
        if self.result_queue is None:
            return

        while True:
            try:
                message = self.result_queue.get_nowait()
            except queue.Empty:
                break

            with self.lock:
                if message["type"] == "status":
                    worker_id = message["worker_id"]
                    self.worker_status[worker_id] = {
                        "state": message["state"],
                        "tasks": message["tasks"],
                        "found": message["found"],
                        "current_task": message["current_task"],
                    }
                elif message["type"] == "solution":
                    if len(self.solutions) < MAX_SAVED_SOLUTIONS:
                        self.solutions.append(message["schedule"])

    def _monitor_workers(self):
        while any(process.is_alive() for process in self.processes):
            self._read_messages()

            timeout_hit = False
            with self.lock:
                if self.cfg["mode"] == "TIMEOUT" and self.state == "running":
                    if self.get_elapsed_seconds() >= self.cfg["timeout_seconds"]:
                        timeout_hit = True

            if timeout_hit:
                self._log("Vypršel timeout, zastavuji workery")
                self.stop_event.set()
                self.run_event.set()

            time.sleep(0.1)

        self._read_messages()
        for process in self.processes:
            process.join(timeout=1.0)

        with self.lock:
            if self.pause_start is not None:
                self.end_time = self.pause_start
            else:
                self.end_time = time.time()
            self.pause_start = None

            if self.cfg["mode"] == "LIMIT" and self.shared_found.value >= self.cfg["limit"]:
                self.state = "finished"
            elif self.stop_event.is_set():
                self.state = "stopped"
            else:
                self.state = "finished"

        self._log(
            f"Konec ({self.state}) | nalezeno={self.get_total_found()} | "
            f"čas={self.get_elapsed_seconds():.2f} s"
        )

    def pause(self):
        with self.lock:
            if self.state != "running":
                return False
            self.run_event.clear()
            self.pause_start = time.time()
            self.state = "paused"
        self._log("Pozastaveno")
        return True

    def resume(self):
        with self.lock:
            if self.state != "paused":
                return False
            self.paused_total += time.time() - self.pause_start
            self.pause_start = None
            self.state = "running"
            self.run_event.set()
        self._log("Obnoveno")
        return True

    def stop(self):
        if not self.processes:
            return

        if self.state in ("running", "paused"):
            self._log("Zastavení výpočtu")

        self.stop_event.set()
        self.run_event.set()

        for process in self.processes:
            process.join(timeout=2.0)
            if process.is_alive():
                process.terminate()
                process.join(timeout=1.0)

        if self.monitor_thread is not None and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=2.0)

    def restart(self):
        self.stop()
        return self.start()

    def get_elapsed_seconds(self):
        if self.start_time is None:
            return 0.0

        if self.end_time is not None:
            now = self.end_time
        elif self.pause_start is not None:
            now = self.pause_start
        else:
            now = time.time()

        return max(0.0, now - self.start_time - self.paused_total)

    def _count_found_unlocked(self):
        if self.cfg and self.cfg["mode"] == "LIMIT" and self.shared_found is not None:
            return self.shared_found.value
        return sum(info["found"] for info in self.worker_status.values())

    def get_total_found(self):
        with self.lock:
            return self._count_found_unlocked()

    def get_status(self):
        with self.lock:
            workers_copy = {
                worker_id: dict(info)
                for worker_id, info in sorted(self.worker_status.items())
            }
            return {
                "state": self.state,
                "mode": self.cfg["mode"] if self.cfg else None,
                "found": self._count_found_unlocked(),
                "saved_samples": len(self.solutions),
                "elapsed": self.get_elapsed_seconds(),
                "workers": workers_copy,
                "errors": list(self.errors),
                "log_dir": self.log_dir,
            }
