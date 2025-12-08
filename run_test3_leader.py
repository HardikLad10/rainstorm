
import subprocess
import sys
import argparse

# --- CONFIGURABLE PARAMETERS ---
PATTERN_B = "Sim" 
INPUT_RATE = "100" # Demo might change this
EXACTLY_ONCE = "False" # Check requirements. Test 3 is Autoscale. Usually relaxed consistency allowed? Or assumed EO? Setup says App 2.
# Req 9.3: Run App 2 on Dataset 2. Autoscaling enabled.
AUTOSCALE = "True"
LW = "100" # Demo provided
HW = "200" # Demo provided
SRC_FILE = "dataset2.csv"
DEST_FILE = "app2_result"
HYDFS_PORT = "5000"
# -------------------------------

def main():
    parser = argparse.ArgumentParser(description="Run Test 3 Leader (Autoscale)")
    parser.add_argument("--ip", required=True, help="Leader IP")
    parser.add_argument("--port", required=True, help="Leader Port")
    parser.add_argument("--introducer", required=True, help="Introducer IP:Port")
    parser.add_argument("--rate", default=INPUT_RATE, help="Input Rate")
    parser.add_argument("--lw", default=LW, help="Low Watermark")
    parser.add_argument("--hw", default=HW, help="High Watermark")
    
    args = parser.parse_args()

    # Construct RainStorm arguments
    # rainstorm.py --args -- n_stages n_tasks op1 arg1 op2 arg2 src dest eo auto rate lw hw
    
    cmd = [
        sys.executable, "rainstorm.py",
        "--ip", args.ip,
        "--port", args.port,
        "--introducer", args.introducer,
        "--hydfs_mp2_port", HYDFS_PORT,
        "--",
        "2", # N Stages
        "3", # N Tasks
        "op_filter.py", PATTERN_B,
        "op_transform.py", "None", # No args for transform?
        SRC_FILE,
        DEST_FILE,
        EXACTLY_ONCE,
        AUTOSCALE,
        args.rate,
        args.lw,
        args.hw
    ]
    
    print("Executing Command:")
    print(" ".join(cmd))
    print("\nStarting Leader... (Remember to type 'start' in the leader console once workers are ready)")
    
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
