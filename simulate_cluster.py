import subprocess
import time
import os
import signal
import sys

# Simulation Config
NUM_NODES = 10
BASE_PORT = 5000 # Ports: 5000, 5010, ..., 5090
INTRODUCER_PORT = 5000
INTRODUCER = f"127.0.0.1:{INTRODUCER_PORT}"

processes = []

def start_cluster():
    print(f"Starting {NUM_NODES} RainStorm nodes...")
    
    # Start Introducer (Leader) first
    log_file_leader = f"sim_node_leader.log"
    print(f"Starting Leader on port {INTRODUCER_PORT}")
    
    # Leader runs RainStorm with MP2 inside
    # But wait, rainstorm.py creates MP2 Daemon.
    # We want to start 10 rainstorm.py instances.
    # One is Leader, rest are Workers?
    # No, all start as 'nodes' with MP2. 
    # The 'Leader' for RainStorm Application is the one where we run the `RainStorm ...` command.
    # BUT, the `RainStorm` command creates the *Application*. 
    # It *is* the Leader for that run.
    # The Workers are just waiting?
    # `rainstorm.py` has two modes:
    # 1. Leader (if N-stages args provided) -> starts task scheduling.
    # 2. Worker (if only MP2 args provided) -> waits for commands.
    
    # So we need to start 10 Worker processes FIRST.
    # Then we run the Leader process (which is the RainStorm Application Submission).
    # Wait, the Leader process ITSELF is also a Node?
    # "The RainStorm cluster has N server machines... One of them is the Leader... remaining N-1 are Workers"
    # "Tasks are scheduled on Worker machines."
    # "Leader is responsible for... scheduling... assume Leader will never fail."
    
    # So we should start 10 "Worker" instances (MP2 daemons basically). 
    # BUT one of them will act as the "Leader Node"?
    # Actually, the Leader Logic is in `rainstorm.py`.
    # When we run obtaining the "Leader" instance, it joins the cluster?
    # Or does it use an existing MP2 daemon?
    # My `rainstorm.py` initializes a NEW MP2 daemon.
    # So if I run 10 Workers, I have 10 MP2 nodes.
    # If I then run `python rainstorm.py <Args> ... --port X`, it will try to bind port X.
    # If port X is already taken by a Worker, it will fail.
    
    # Correct Architecture:
    # We have N machines.
    # On Leader Machine: We run `RainStorm <Args>`.
    # On Worker Machines: We run `RainStorm --port ...` (Wait mode).
    # For Simulation:
    # We start 9 Worker instances on ports 5010..5090.
    # Their Introducer is 5000 (which will be the Leader).
    # BUT the Leader hasn't started yet!
    # So Workers will fail to join?
    # MP2 should retry joining or wait?
    # `membership.py`: `send_join()` is called once at startup.
    # If introducer is down, it fails.
    # So we MUST start the Leader first.
    
    # But the Leader is the Application!
    # "Execute the program for real on these 10 simulated instances"
    # So I should start the Application (Leader) on port 5000.
    # AND I should start 9 Workers on other ports.
    
    # Wait, if I start Leader (App) on 5000, it parses topology, waits for workers.
    # THEN I start Workers. They join 5000.
    # Leader sees them join.
    # Leader schedules tasks.
    
    # So:
    # 1. Start Simulated Cluster = Start 9 Workers? 
    #    And let the Test Script start the Leader?
    #    Yes, that makes sense.
    # 2. Or Start 10 "Nodes" and then select one to be Leader?
    #    The `rainstorm.py` logic separates "Run as Leader" vs "Run as Worker" based on args.
    #    So I cannot just start a generic "Node".
    #    I must start 9 Workers.
    #    The 10th "Machine" (Powerd by Port 5000) will be started by the Test Script as the Leader.
    
    # Ensure logs directory
    if not os.path.exists("sim_logs"):
        os.makedirs("sim_logs")
        
    for i in range(1, NUM_NODES): # 1 to 9
        port = BASE_PORT + (i * 10)
        cmd = [
            sys.executable, "rainstorm.py",
            "--port", str(port),
            "--introducer", INTRODUCER,
            "--ip", "127.0.0.1"
        ]
        
        log_file = open(f"sim_logs/worker_{port}.log", "w")
        p = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
        processes.append(p)
        print(f"Started Worker on port {port} (PID {p.pid})")
        
    print("Cluster (Workers) started. Ready for Leader.")
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping cluster...")
        for p in processes:
            p.terminate()
            
if __name__ == "__main__":
    start_cluster()
