
import subprocess
import sys
import argparse

# --- CONFIGURABLE PARAMETERS ---
PATTERN_A = "Sim" 
KEY_COL = "3" # 0-indexed column for grouping (N-th column from requirements)
# For op_filter: needs "pattern,column_index" format to properly partition by key
FILTER_ARGS = f"{PATTERN_A},{KEY_COL}"
INPUT_RATE = "100"
EXACTLY_ONCE = "True"
AUTOSCALE = "False"
LW = "0"
HW = "0"
SRC_FILE = "dataset1.csv"
DEST_FILE = "app1_result"
HYDFS_PORT = "5000"
# -------------------------------

def main():
    parser = argparse.ArgumentParser(description="Run Test 1 Leader")
    parser.add_argument("--ip", required=True, help="Leader IP")
    parser.add_argument("--port", required=True, help="Leader Port")
    parser.add_argument("--introducer", required=True, help="Introducer IP:Port")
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
        "op_filter.py", FILTER_ARGS,  # "pattern,column_index" for proper key extraction
        "op_count.py", "None",  # op_count uses key from filter stage, no extra args needed
        SRC_FILE,
        DEST_FILE,
        EXACTLY_ONCE,
        AUTOSCALE,
        INPUT_RATE,
        LW,
        HW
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
