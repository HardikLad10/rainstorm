#!/usr/bin/env python3
import argparse
import json
import os
import signal
import subprocess
import sys
import time

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
LOG_DIR = os.path.join(BASE_DIR, "local_logs")
STATE_FILE = os.path.join(BASE_DIR, "local_cluster_state.json")

HYDFS_BASE_PORT = 5000
HYDFS_COUNT = 10
RAIN_BASE_PORT = 6100
RAIN_COUNT = 10  # 1 leader + 9 workers


def ensure_log_dir():
    os.makedirs(LOG_DIR, exist_ok=True)


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"hydfs": [], "rainstorm_workers": [], "rainstorm_leader": None}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def _spawn(cmd, log_path):
    ensure_log_dir()
    log_file = open(log_path, "w")
    return subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)


def start_hydfs():
    state = load_state()
    introducer = f"127.0.0.1:{HYDFS_BASE_PORT}"
    procs = []
    for idx in range(HYDFS_COUNT):
        port = HYDFS_BASE_PORT + idx
        cmd = [
            sys.executable,
            os.path.join(BASE_DIR, "hydfs_service.py"),
            "--port",
            str(port),
            "--introducer",
            introducer,
            "--ip",
            "127.0.0.1",
        ]
        log_path = os.path.join(LOG_DIR, f"hydfs_{port}.log")
        proc = _spawn(cmd, log_path)
        procs.append({"pid": proc.pid, "port": port, "log": log_path})
    state["hydfs"] = procs
    save_state(state)
    print(f"Started {len(procs)} HyDFS nodes on ports {HYDFS_BASE_PORT}-{HYDFS_BASE_PORT + HYDFS_COUNT - 1}")


def _kill_pids(pids, label):
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
        except PermissionError:
            continue
    time.sleep(0.5)
    for pid in pids:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            continue
        except PermissionError:
            continue
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            pass
    if pids:
        print(f"Killed {len(pids)} {label}")


def stop_hydfs():
    state = load_state()
    pids = [p["pid"] for p in state.get("hydfs", [])]
    _kill_pids(pids, "HyDFS processes")
    state["hydfs"] = []
    save_state(state)


def start_rainstorm_workers():
    state = load_state()
    introducer = f"127.0.0.1:{RAIN_BASE_PORT}"
    procs = []
    for idx in range(1, RAIN_COUNT):
        port = RAIN_BASE_PORT + idx
        cmd = [
            sys.executable,
            os.path.join(BASE_DIR, "rainstorm.py"),
            "--port",
            str(port),
            "--introducer",
            introducer,
            "--ip",
            "127.0.0.1",
            "--hydfs_mp2_port",
            str(HYDFS_BASE_PORT),
        ]
        log_path = os.path.join(LOG_DIR, f"rain_worker_{port}.log")
        proc = _spawn(cmd, log_path)
        procs.append({"pid": proc.pid, "port": port, "log": log_path})
    state["rainstorm_workers"] = procs
    save_state(state)
    print(f"Started {len(procs)} RainStorm workers on ports {RAIN_BASE_PORT + 1}-{RAIN_BASE_PORT + RAIN_COUNT - 1}")


def stop_rainstorm_workers():
    state = load_state()
    pids = [p["pid"] for p in state.get("rainstorm_workers", [])]
    _kill_pids(pids, "RainStorm workers")
    state["rainstorm_workers"] = []
    save_state(state)
    # Clean up any orphaned task_manager processes
    subprocess.run(["pkill", "-f", "task_manager.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def build_leader_cmd(test_id, args):
    introducer = f"127.0.0.1:{RAIN_BASE_PORT}"
    base_cmd = [
        sys.executable,
        os.path.join(BASE_DIR, "rainstorm.py"),
        "--port",
        str(RAIN_BASE_PORT),
        "--introducer",
        introducer,
        "--ip",
        "127.0.0.1",
        "--hydfs_mp2_port",
        str(HYDFS_BASE_PORT),
        "--auto_start",
        "--",
    ]

    if test_id == 0:
        return base_cmd + [
            "1",
            "3",
            "op_identity.py",
            "None",
            args.src or "dataset1.csv",
            args.dest or "test0_output",
            "True",
            "False",
            str(args.rate or 100),
            "0",
            "0",
        ]
    if test_id in (1, 2):
        pattern = args.pattern or "Sim"
        key_col = args.key_col if args.key_col is not None else 3
        return base_cmd + [
            "2",
            "3",
            "op_filter.py",
            f"{pattern},{key_col}",
            "op_count.py",
            "None",
            args.src or "dataset1.csv",
            args.dest or ("test2_output" if test_id == 2 else "test1_output"),
            "True",
            "False",
            str(args.rate or 100),
            "0",
            "0",
        ]
    if test_id == 3:
        pattern_b = args.pattern or "Sim"
        lw = args.lw if args.lw is not None else 50
        hw = args.hw if args.hw is not None else 120
        return base_cmd + [
            "2",
            "3",
            "op_filter.py",
            pattern_b,
            "op_transform.py",
            "None",
            args.src or "dataset2.csv",
            args.dest or "test3_output",
            "False",
            "True",
            str(args.rate or 100),
            str(lw),
            str(hw),
        ]
    raise ValueError(f"Unknown test id {test_id}")


def start_leader(test_id, args):
    state = load_state()
    cmd = build_leader_cmd(test_id, args)
    log_path = os.path.join(LOG_DIR, f"leader_test{test_id}.log")
    proc = _spawn(cmd, log_path)
    state["rainstorm_leader"] = {"pid": proc.pid, "log": log_path, "test": test_id}
    save_state(state)
    print(f"Started RainStorm leader for test {test_id} (PID {proc.pid})")
    return proc


def stop_leader():
    state = load_state()
    leader = state.get("rainstorm_leader")
    if leader:
        _kill_pids([leader["pid"]], "RainStorm leader")
        state["rainstorm_leader"] = None
        save_state(state)


def run_test(test_id, args):
    if not load_state().get("rainstorm_workers"):
        print("Workers not running; start them first with start-rainstorm-workers.")
        return
    proc = start_leader(test_id, args)
    if test_id == 2:
        failure_delay = args.failure_delay if args.failure_delay is not None else 10
        time.sleep(failure_delay)
        try:
            out = subprocess.check_output(["pgrep", "-f", "task_stage0"], text=True).strip().splitlines()
            if out:
                victim = int(out[0])
                os.kill(victim, signal.SIGKILL)
                print(f"Killed stage0 task PID {victim} to simulate failure.")
            else:
                print("No stage0 task found to kill.")
        except subprocess.CalledProcessError:
            print("No task_stage0 process found to kill.")
    duration = args.duration if args.duration is not None else 40
    time.sleep(duration)
    stop_leader()


def parse_args():
    parser = argparse.ArgumentParser(description="Local 10-node cluster helper")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("start-hydfs")
    sub.add_parser("stop-hydfs")

    sub.add_parser("start-rainstorm-workers")
    sub.add_parser("stop-rainstorm-workers")

    test_parser = sub.add_parser("run-test")
    test_parser.add_argument("test", type=int, choices=[0, 1, 2, 3], help="Test id to run")
    test_parser.add_argument("--pattern", help="Pattern for filter operator")
    test_parser.add_argument("--key-col", type=int, dest="key_col", help="Key column for App1")
    test_parser.add_argument("--rate", type=int, help="Input rate")
    test_parser.add_argument("--lw", type=int, help="Low watermark for autoscale")
    test_parser.add_argument("--hw", type=int, help="High watermark for autoscale")
    test_parser.add_argument("--src", help="Source filename (HyDFS key)")
    test_parser.add_argument("--dest", help="Destination filename on HyDFS")
    test_parser.add_argument("--duration", type=int, help="Seconds to run before stopping leader")
    test_parser.add_argument("--failure-delay", type=int, dest="failure_delay", help="Seconds before killing a stage0 task (test2 only)")

    return parser.parse_args()


def main():
    args = parse_args()
    if args.cmd == "start-hydfs":
        start_hydfs()
    elif args.cmd == "stop-hydfs":
        stop_hydfs()
    elif args.cmd == "start-rainstorm-workers":
        start_rainstorm_workers()
    elif args.cmd == "stop-rainstorm-workers":
        stop_rainstorm_workers()
    elif args.cmd == "run-test":
        run_test(args.test, args)
    else:
        print("No command provided. Use -h for help.")


if __name__ == "__main__":
    main()
