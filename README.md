# RainStorm: Distributed Stream Processing Framework

[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![Distributed Systems](https://img.shields.io/badge/distributed-systems-green.svg)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A production-grade distributed stream processing framework built from scratch in Python, enabling real-time data analysis across multi-node clusters with **exactly-once semantics**, **automatic fault tolerance**, and **dynamic autoscaling**—similar to Apache Storm and Spark Streaming.

z

## 🏗️ Architecture

### System Design

```
┌─────────────────────────────────────────────────────────────┐
│                       Leader Node                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │   Scheduler  │  │   Resource   │  │   Failure    │      │
│  │              │  │   Manager    │  │   Monitor    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            │
         ┌──────────────────┼──────────────────┐
         │                  │                  │
    ┌────▼────┐        ┌────▼────┐       ┌────▼────┐
    │ Worker  │        │ Worker  │       │ Worker  │
    │  Node   │        │  Node   │       │  Node   │
    └─────────┘        └─────────┘       └─────────┘
         │                  │                  │
    ┌────▼────┐        ┌────▼────┐       ┌────▼────┐
    │  Tasks  │        │  Tasks  │       │  Tasks  │
    │  (3+)   │        │  (3+)   │       │  (3+)   │
    └─────────┘        └─────────┘       └─────────┘
```

### Core Components

1. **Leader Node**
   - Task scheduling and lifecycle management
   - Resource Manager for autoscaling decisions
   - Failure detection and automatic recovery
   - Real-time metrics aggregation

2. **Worker Nodes**
   - Execute assigned processing tasks
   - Local task monitoring and health reporting
   - Integration with HyDFS for persistence

3. **Task Manager**
   - Per-task execution with operator loading
   - Write-Ahead Logging (WAL) for exactly-once
   - Retransmission and acknowledgment protocol
   - Rate limiting and metrics collection

## 🚀 Quick Start

### Prerequisites

```bash
# Python 3.12 or higher
python3.12 --version

# Install dependencies
pip install grpcio grpcio-tools protobuf aiofiles aioconsole pyyaml
```

### Starting the Cluster

#### 1. Start HyDFS (Distributed File System)

```bash
# On Leader Node (VM1)
python3.12 hydfs_service.py --port 5000 --introducer <LEADER_IP>:5000 --ip <LEADER_IP>

# On Worker Nodes (VM2-10)
python3.12 hydfs_service.py --port 5000 --introducer <LEADER_IP>:5000 --ip <WORKER_IP>
```

#### 2. Upload Dataset

```bash
# Upload input data to HyDFS
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv
```

#### 3. Start RainStorm

**Leader Node:**
```bash
python3.12 rainstorm.py \
  --port 6000 \
  --introducer <LEADER_IP>:6000 \
  --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 \
  <NSTAGES> <NTASKS> \
  <OP1_EXE> <OP1_ARGS> \
  [<OP2_EXE> <OP2_ARGS>] \
  <SRC_FILE> <DEST_FILE> \
  <EXACTLY_ONCE> <AUTOSCALE> \
  <INPUT_RATE> <LW> <HW>
```

**Worker Nodes:**
```bash
python3.12 rainstorm.py \
  --port 6000 \
  --introducer <LEADER_IP>:6000 \
  --ip <WORKER_IP> \
  --hydfs_mp2_port 5000
```

#### 4. Start Processing

In the Leader console, type:
```
start
```

## 📖 Usage Examples

### Example 1: Filter & Count (Exactly-Once Semantics)

Filter lines containing "Sign" and count by column 2:

```bash
# Leader Node
python3.12 rainstorm.py \
  --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 \
  --hydfs_mp2_port 5000 \
  2 3 \
  op_filter.py "Sign,2" \
  op_count.py "None" \
  dataset1.csv output_result \
  true false 100
```

**Pipeline:**
```
Source → Filter (grep "Sign") → Count (by column 2) → Output
```

### Example 2: Filter & Transform with Autoscaling

Filter and extract first 3 fields with dynamic scaling:

```bash
# Leader Node
python3.12 rainstorm.py \
  --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 \
  --hydfs_mp2_port 5000 \
  2 3 \
  op_filter.py "Sign" \
  op_transform.py "None" \
  dataset2.csv output_transform \
  false true 100 50 150
```

**Parameters:**
- `INPUT_RATE`: 100 tuples/sec
- `LW` (Low Watermark): 50 tuples/sec → scale down
- `HW` (High Watermark): 150 tuples/sec → scale up

### Example 3: Identity Operator (Basic Test)

Pass-through all data unchanged:

```bash
python3.12 rainstorm.py \
  --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 \
  --hydfs_mp2_port 5000 \
  1 3 \
  op_identity.py None \
  dataset1.csv output_identity \
  true false 100
```

## 🛠️ Built-in Operators

### Filter Operator (`op_filter.py`)

Filters lines matching a pattern and extracts a key column:

```python
# Usage: op_filter.py "<PATTERN>,<COLUMN_INDEX>"
# Example: op_filter.py "Sign,2"
```

### Transform Operator (`op_transform.py`)

Applies custom transformations (e.g., extract first N fields):

```python
# Usage: op_transform.py "None"
```

### Count Operator (`op_count.py`)

Aggregates by key and maintains running counts:

```python
# Usage: op_count.py "None"
```

### Identity Operator (`op_identity.py`)

Passes tuples through unchanged (for testing):

```python
# Usage: op_identity.py None
```

## 🎮 Leader Console Commands

Once RainStorm is running, use these commands in the Leader console:

| Command | Description |
|---------|-------------|
| `start` | Begin task execution |
| `list_tasks` | Show all tasks (VM, PID, Op, Log) |
| `list_workers` | Display all worker nodes |
| `kill_task <VM> <PID>` | Manually kill a task (for testing) |

## 🧪 Testing & Validation

### Test 1: Correctness & Performance

```bash
# Run Filter & Count on dataset1.csv
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 op_filter.py "Sign,2" op_count.py "None" \
  dataset1.csv output_test1 true false 100
```

**Verification:**
```bash
# Download output
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get output_test1 ./test1_output.txt

# Check for duplicates (should be 0)
sort ./test1_output.txt | uniq -d | wc -l

# Verify counts
sort ./test1_output.txt | uniq -c | sort -rn | head -10
```

### Test 2: Exactly-Once Under Failure

```bash
# Run same as Test 1 with different output file
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 op_filter.py "Sign,2" op_count.py "None" \
  dataset1.csv output_test2 true false 100

# In Leader console:
# 1. Type: list_tasks
# 2. Kill a stage0 task: ssh <VM> "kill -9 <PID>"
# 3. Observe automatic recovery in logs
```

**Verification:**
```bash
# Compare with Test 1 (should be identical after sorting)
sort ./test1_output.txt > test1_sorted.txt
sort ./test2_output.txt > test2_sorted.txt
diff test1_sorted.txt test2_sorted.txt
# No output = 100% correctness ✅
```

### Test 3: Autoscaling

```bash
# Run with autoscaling enabled
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 op_filter.py "Sign" op_transform.py "None" \
  dataset2.csv output_test3 false true 100 50 150

# Watch Leader console for autoscaling messages:
# "Stage 0 Load 180.00 > HW 150. Scaling Up."
# "Stage 1 Load 40.00 < LW 50. Scaling Down."
```

### Test 4: WAL Files (Exactly-Once Mechanism)

```bash
# View local WAL file
ls -la *_wal.log.local

# View WAL content (shows processed tuple IDs)
head -20 task_source_task_*_wal.log.local

# Download WAL from HyDFS
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get task_source_task_<RUN_ID>_wal.log ./wal_demo.txt
```

## 🔬 Technical Deep Dive

### Exactly-Once Semantics Implementation

1. **Write-Ahead Logging (WAL)**
   - Each task maintains append-only log in HyDFS
   - Tuple IDs tracked: processed and acknowledged
   - Logs persisted before emitting downstream

2. **Duplicate Detection**
   - Receiving tasks check tuple IDs against processed set
   - Duplicates acknowledged but not re-processed
   - Ensures idempotent processing

3. **Acknowledgment Protocol**
   - Downstream tasks send ACKs after processing
   - Upstream maintains pending tuples for retransmission
   - Timeout-based retries (1 second)

4. **Failure Recovery**
   - Leader detects task failures via heartbeat timeout
   - Restarts tasks with preserved identity
   - Tasks replay WAL to restore state

### Autoscaling Algorithm

```python
# Pseudocode
for each stage:
    avg_load = sum(task_rates) / num_tasks
    
    if avg_load > HIGH_WATERMARK:
        add_task_to_stage(stage_id)
        log("Scaling Up")
    
    elif avg_load < LOW_WATERMARK:
        remove_task_from_stage(stage_id)
        log("Scaling Down")
```

**Features:**
- Per-stage monitoring (independent decisions)
- Sub-5 second response time
- Automatic hash partition re-balancing
- Cooldown period to prevent oscillation

### Hash Partitioning

```python
# Consistent hashing for load balancing
key_hash = int(hashlib.md5(key.encode()).hexdigest(), 16)
target_task_idx = key_hash % num_downstream_tasks
```

**Benefits:**
- Even distribution across tasks
- Scalable to any cluster size
- Deterministic routing for stateful operators

## 📁 Project Structure

```
rainstorm/
├── rainstorm.py           # Leader & Worker orchestration
├── task_manager.py        # Task execution engine
├── protocol.py            # Custom TCP protocol
├── hydfs_service.py       # Distributed file system
├── hydfs_client.py        # HyDFS client library
├── op_filter.py           # Filter operator
├── op_count.py            # Count operator
├── op_transform.py        # Transform operator
├── op_identity.py         # Identity operator
├── scripts/
│   ├── start_hydfs_cluster.sh
│   ├── start_rainstorm_workers.sh
│   └── stop_all.sh
└── dataset/
    ├── dataset1.csv
    └── dataset2.csv
```

## 🔧 Configuration

### Command Line Arguments

| Argument | Description | Example |
|----------|-------------|---------|
| `NSTAGES` | Number of processing stages | `2` |
| `NTASKS` | Tasks per stage | `3` |
| `OP_EXE` | Operator executable | `op_filter.py` |
| `OP_ARGS` | Operator arguments | `"Sign,2"` |
| `SRC_FILE` | Input file (HyDFS) | `dataset1.csv` |
| `DEST_FILE` | Output file (HyDFS) | `output_result` |
| `EXACTLY_ONCE` | Enable exactly-once | `true/false` |
| `AUTOSCALE` | Enable autoscaling | `true/false` |
| `INPUT_RATE` | Source rate (tuples/sec) | `100` |
| `LW` | Low watermark | `50` |
| `HW` | High watermark | `150` |

### Environment Variables

```bash
export HYDFS_PORT=5000      # HyDFS service port
export RAINSTORM_PORT=6000  # RainStorm service port
export LEADER_IP=<IP>       # Leader node IP address
```

## 📝 Logging

All components generate timestamped logs:

- **Leader logs**: `rainstorm_<PORT>_<TIMESTAMP>.log`
- **Task logs**: `task_<TASK_ID>_<TIMESTAMP>.log`
- **WAL logs**: `task_<TASK_ID>_<RUN_ID>_wal.log`

**Log Events:**
- Task start/restart
- Tuple processing
- Duplicate rejections
- Autoscaling decisions
- Failure detection

**Example log entries:**
```
[2024-12-08 10:15:32] Task Started: VM=172.22.95.225:6000, PID=12345, Op=op_filter.py
[2024-12-08 10:15:45] Stage 1 Load 180.50 > HW 150. Scaling Up.
[2024-12-08 10:16:02] Duplicate tuple rejected: source_task_1234
[2024-12-08 10:16:15] Task Restarted: VM=172.22.155.40:6000, PID=12456
```

## 🐛 Troubleshooting

### Issue: Workers don't join cluster

**Solution:**
```bash
# Check HyDFS membership
echo 'LIST_MEM' | nc <LEADER_IP> 5002

# Verify worker processes
ps aux | grep rainstorm

# Wait 5-10 seconds after starting workers before typing 'start'
```

### Issue: Empty output file

**Solution:**
```bash
# Verify dataset is in HyDFS
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 ls

# Check pattern matches in dataset
grep -c '<PATTERN>' dataset/dataset1.csv

# Check task logs for errors
tail -f task_*.log
```

### Issue: Port already in use

**Solution:**
```bash
# Kill stale processes
pkill -f rainstorm.py
pkill -f hydfs_service.py

# Or kill by port
lsof -ti :6000 | xargs kill -9
lsof -ti :5000 | xargs kill -9
```

## 🚦 Cleanup

```bash
# Stop all RainStorm processes
pkill -f rainstorm.py
pkill -f task_manager.py

# Stop HyDFS
pkill -f hydfs_service.py

# Remove logs (optional)
rm -f rainstorm_*.log task_*.log *_wal.log.local
```

## 📈 Performance Tuning

### Increasing Throughput

1. **Increase tasks per stage**: More parallelism
   ```bash
   # Change NTASKS from 3 to 5
   python3.12 rainstorm.py ... 2 5 ...
   ```

2. **Optimize input rate**: Balance source throughput
   ```bash
   # Increase INPUT_RATE from 100 to 200
   python3.12 rainstorm.py ... true false 200
   ```

3. **Adjust autoscaling watermarks**: Fine-tune scaling triggers
   ```bash
   # Tighter thresholds: LW=80, HW=120
   python3.12 rainstorm.py ... false true 100 80 120
   ```

### Reducing Latency

- Disable exactly-once for non-critical workloads
- Use local file system instead of HyDFS for source
- Reduce WAL flush interval (code modification)

## 🤝 Contributing

This is an academic project, but feedback and suggestions are welcome! Feel free to:

1. Open an issue for bugs or questions
2. Submit pull requests for improvements
3. Share your use cases and results

## 📄 License

MIT License - see LICENSE file for details

## 🎓 Academic Context

This project was developed as part of **CS 425: Distributed Systems** at the University of Illinois Urbana-Champaign, in collaboration with Puan Wang(puanw2@illinois.edu). It demonstrates:

- **Distributed computing**: Leader-worker coordination, gossip protocols
- **Stream processing**: Real-time pipelines, backpressure, rate limiting
- **Fault tolerance**: Exactly-once semantics, state recovery, failure detection
- **System design**: Scalable architecture, resource management, performance optimization

## 📚 Related Projects

This framework builds on previous coursework:

- **MP2**: Gossip-based membership protocol for failure detection
- **MP3**: HyDFS - Distributed file system with replication
- **MP4**: RainStorm - Stream processing framework (this project)

## 🔗 References

- [Apache Storm](https://storm.apache.org/) - Inspiration for stream processing model
- [Apache Spark Streaming](https://spark.apache.org/streaming/) - Reference for micro-batch processing
- [Apache Flink](https://flink.apache.org/) - Exactly-once semantics research

---

**Built with ❤️ for distributed systems**

For detailed deployment instructions, see [DEMO_TEST_COMMAND_SHEET.md](DEMO_TEST_COMMAND_SHEET.md)

For project summary and technical details, see [PROJECT_SUMMARY_NOTION.md](PROJECT_SUMMARY_NOTION.md)


