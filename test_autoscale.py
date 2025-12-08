import subprocess
import time
import os
import signal
import sys

# Test Config
INPUT_RATE = 100
LW = 10
HW = 20
DURATION = 60 

def run_test():
    print("Starting Test 3: Autoscaling")
    
    # App 2: Filter (Pattern B) -> Transform
    # Pattern B = "Traffic"
    # Transform fields 1-3
    
    cmd = [
        sys.executable, "rainstorm.py",
        "--port", "5000",
        "--introducer", "127.0.0.1:5000",
        "--ip", "127.0.0.1",
        "2", "3",
        "op_filter.py", "Traffic,0",
        "op_transform.py", "None",
        "dataset/dataset2.csv", "hydfs_dest_auto.txt",
        "False", "True", # ExactOnce=False, AutoScale=True
        str(INPUT_RATE), str(LW), str(HW)
    ]
    
    log_file = open("sim_logs/leader_test3.log", "w")
    print(f"Running Leader Command: {' '.join(cmd)}")
    
    leader_process = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
    
    try:
        time.sleep(DURATION)
    finally:
        print("Stopping Leader...")
        leader_process.terminate()
        leader_process.wait()
        
    print("Test 3 Completed.")

if __name__ == "__main__":
    run_test()
