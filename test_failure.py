import subprocess
import time
import os
import signal
import sys
import random

# Test Config
INPUT_RATE = 100
DURATION = 40 # seconds

def run_test():
    print("Starting Test 2: Failure Recovery")
    
    # Start Leader (Application 1)
    # Same as Test 1
    cmd = [
        sys.executable, "rainstorm.py",
        "--port", "5000",
        "--port", "5000",
        "--introducer", "127.0.0.1:5000",
        "--ip", "127.0.0.1",
        "2", "3",
        "op_filter.py", "Traffic,0",
        "op_count.py", "None",
        "dataset/dataset1.csv", "hydfs_dest_fail.txt",
        "True", "False", str(INPUT_RATE), "0", "0"
    ]
    
    log_file = open("sim_logs/leader_test2.log", "w")
    print(f"Running Leader Command: {' '.join(cmd)}")
    
    leader_process = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
    
    try:
        # Run for 15 seconds
        time.sleep(15)
        
        # Kill a Task
        # How to find a task?
        # Check logs or query `list_tasks`.
        # Since we can't interact easily with stdin in this script,
        # we can kill a Worker process?
        # But RainStorm logic: "failure of worker".
        # If I kill a Worker process (e.g. 5030), all tasks on it fail.
        # Leader should detect and reschedule.
        
        # Pick a random worker port (excluding 5000 leader)
        victim_port = 5030 # fixed for reproducibility
        print(f"Killing Worker on port {victim_port}...")
        
        # Find python process with this port?
        # I don't have PIDs easily here.
        # BUT `sim_logs/worker_{victim_port}.log` might help?
        # Or just rely on the fact that I started them in `simulate_cluster.py`?
        # Wait, `simulate_cluster.py` is running in background. I don't have access to its PIDs here.
        # I can use `taskkill` if I knew the PID.
        
        # Alternative: The Leader has a `kill_tasks` command.
        # But I need to input it into Leader's stdin.
        # `leader_process.stdin.write(b"kill_task ...\n")`?
        # `rainstorm.py` reads from `input()`.
        # I can write to stdin!
        
        # But first I need to know a task ID.
        # `list_tasks` output needed.
        # I can blindly kill `stage0_task0`.
        
        # However, `rainstorm.py` `kill_task` sends a command to Worker to kill the task process.
        # It does NOT kill the Worker itself.
        # Test Req: "terminate a RainStorm task process... send kill -9... not a graceful shutdown"
        # The `kill_task` command in `rainstorm.py` sends `CMD_KILL_TASK`.
        # Worker receives it and does `os.kill(proc.pid, signal.SIGKILL)`.
        # This simulates task failure.
        
        print("Sending kill_task stage0_task0 to Leader...")
        # We need to ensure stdin is piped.
        # Popen default stdin is None (inherit).
        # We need PIPE.
        
        # Wait, I started it with default.
        # I should have used PIPE.
        # Let's restart leader with PIPE.
    except Exception:
        pass
    finally:
        pass
        
    leader_process.terminate()

def run_test_with_input():
    print("Starting Test 2: Failure Recovery (Interactive)")
    
    cmd = [
        sys.executable, "rainstorm.py",
        "--port", "5000",
        "--introducer", "127.0.0.1:5000",
        "--ip", "127.0.0.1",
        "2", "3",
        "op_filter.py", "Traffic,0",
        "op_count.py", "None",
        "dataset/dataset1.csv", "hydfs_dest_fail.txt",
        "True", "False", str(INPUT_RATE), "0", "0"
    ]
    
    log_file = open("sim_logs/leader_test2.log", "w")
    
    leader_process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log_file, stderr=subprocess.STDOUT, text=True)
    
    try:
        time.sleep(15)
        print("Killing stage0_task0...")
        leader_process.stdin.write("kill_task stage0_task0\n")
        leader_process.stdin.flush()
        
        time.sleep(25) # Run for rest
    finally:
        print("Stopping Leader...")
        leader_process.terminate()
        leader_process.wait()
        
    print("Test 2 Completed.")

if __name__ == "__main__":
    run_test_with_input()
