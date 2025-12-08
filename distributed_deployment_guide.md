
# RainStorm Distributed Deployment Guide

This guide details the procedure for deploying **HyDFS** and **RainStorm** across a 10-node Linux cluster. 

> [!IMPORTANT]
> This guide assumes you have copied the full source code logic to all 10 machines.

## 1. Prerequisites

Run the following on **ALL 10 machines** to install dependencies:
```bash
pip install grpcio grpcio-tools protobuf aiofiles aioconsole pyyaml
```

## 2. Cluster Architecture (Port Assignments)

We have decoupled the services to prevent port conflicts.

*   **HyDFS Service**
    *   MP2 Port: `5000` (UDP)
    *   Control Port: `5002` (TCP)
    *   gRPC Port: `5300` (TCP)
*   **RainStorm Service**
    *   MP2 Port: `6000` (UDP)
    *   Control Port: `6002` (TCP)
    *   Leader Port: `6001` (TCP)

## 3. Deployment Steps (Execute in Order)

### Phase 1: Start HyDFS (File System)

You must start the file system service on all 10 machines *before* starting RainStorm or uploading files.

1.  **Start Introducer (Machine 1 / Leader):**
    ```bash
    python3 hydfs_service.py --port 5000 --introducer <LEADER_IP>:5000 --ip <LEADER_IP>
    ```

2.  **Start Other Nodes (Machines 2-10):**
    ```bash
    python3 hydfs_service.py --port 5000 --introducer <LEADER_IP>:5000 --ip <CURRENT_MACHINE_IP>
    ```
    *Verify:* You should see logs indicating successful membership joins (e.g., "Membership List Size: 10").

### Phase 2: Upload Datasets

Upload the required datasets to HyDFS. Execute these commands on the **Leader Machine**.

```bash
# Upload Dataset 1
python3 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv

# Upload Dataset 2 (for Autoscaling Test)
python3 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset2.csv dataset2.csv
```

### Phase 3: Start RainStorm (Stream Processor)

Start the RainStorm system. 

1.  **Start Leader (Machine 1):**
    Use the helper script to configure Test 1 parameters accurately.
    ```bash
    python3 run_test1_leader.py --ip <LEADER_IP> --port 6000 --introducer <LEADER_IP>:6000
    ```
    *Note:* The Leader will start and wait. It will **NOT** schedule tasks yet. It will display a `Leader>` prompt.

2.  **Start Workers (Machines 2-10):**
    SSH into each worker machine and run:
    ```bash
    python3 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <CURRENT_MACHINE_IP> --hydfs_mp2_port 5000
    ```
    *Verify:* On the Leader's terminal, you should see logs like `Member Join: <WORKER_IP>:6000`. Wait until all 9 workers have joined.

3.  **Start Execution:**
    Once all workers are ready, go to the **Leader's terminal** and type:
    ```text
    Leader> start
    ```
    RainStorm will now schedule the tasks and begin processing.

## 4. Running Specific Tests

### Test 1: Application 1 (Filter & Count)
Follow the "Start Leader" step above using `run_test1_leader.py`. This sets up the correct operators (`op_filter.py`, `op_count.py`) and parameters.

### Test 3: Autoscaling
To run the autoscaling test, restart the RainStorm cluster (kill all RainStorm processes first). Then start the Leader using the Test 3 helper:

```bash
python3 run_test3_leader.py --ip <LEADER_IP> --port 6000 --introducer <LEADER_IP>:6000
```
This enables autoscaling and uses `dataset2.csv`.

## 5. Cleaning Up

To stop the cluster:

1.  **Kill RainStorm:** Run `pkill -f rainstorm.py` on all machines.
2.  **Kill HyDFS:** Run `pkill -f hydfs_service.py` on all machines.
