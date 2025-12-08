import subprocess
import time
import os
import signal
import sys

# Test Config
INPUT_RATE = 100
DURATION = 30 # seconds

def run_test():
    print("Starting Test 1: Application 1 (Filter + Count)")
    
    # Ensure dataset exists?
    # dataset/dataset1.csv
    
    # Start Leader (Application 1)
    # RainStorm <Nstages> <Ntasks> <op1> <args1> <op2> <args2> <src> <dest> <eo> <auto> <rate> <lw> <hw> --port 5000 --introducer ...
    
    cmd = [
        sys.executable, "rainstorm.py",
        "--port", "5000",
        "--introducer", "127.0.0.1:5000", # Leader is its own introducer
        "--ip", "127.0.0.1",
        "2", "3", # 2 Stages, 3 Tasks/Stage
        "op_filter.py", "Traffic,0", # Pattern="Traffic", Col=0
        "op_count.py", "None", # Args ignored? Or "None"
        "dataset/dataset1.csv", "hydfs_dest.txt",
        "True", "False", str(INPUT_RATE), "0", "0"
    ]
    
    log_file = open("sim_logs/leader_test1.log", "w")
    print(f"Running Leader Command: {' '.join(cmd)}")
    
    leader_process = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
    
    try:
        # Run for DURATION
        time.sleep(DURATION)
    finally:
        print("Test Duration Over. Stopping Leader...")
        leader_process.terminate()
        leader_process.wait()
        
    print("Test 1 Completed. Check output.")

if __name__ == "__main__":
    run_test()
