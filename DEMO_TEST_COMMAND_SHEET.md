# RainStorm Demo Test Command Sheet

**Last Updated:** December 8, 2025  
**Python Version:** 3.12  
**All commands assume you start from your local machine**

---

## VM IP Addresses Reference

| VM | IP Address |
|----|------------|
| VM1 (Leader) | 172.22.159.39 |
| VM2 | 172.22.95.225 |
| VM3 | 172.22.155.40 |
| VM4 | 172.22.159.40 |
| VM5 | 172.22.95.226 |
| VM6 | 172.22.155.41 |
| VM7 | 172.22.159.41 |
| VM8 | 172.22.95.227 |
| VM9 | 172.22.155.42 |
| VM10 | 172.22.159.42 |

**Leader IP:** `172.22.159.39`  
**HyDFS Port:** `5000`  
**RainStorm Port:** `6000`

---

## Universal Cleanup Command (Use Before Each Test)

```bash
# Kill all stale processes on all VMs
for i in {1..10}; do 
  echo "Cleaning VM$i..."
  ssh VM$i "ps aux | grep -E 'rainstorm|task_manager' | grep python | grep -v grep | awk '{print \$2}' | xargs -r kill -9" 2>/dev/null
done

# Wait for cleanup
sleep 2

# Verify cleanup
for i in {1..10}; do 
  echo -n "VM$i: "
  ssh VM$i "pgrep -af 'rainstorm|task_manager'" 2>/dev/null || echo "(clean)"
done
```

---

## HyDFS Port Cleanup Command (If Port Already in Use)

```bash
# Method 1: Kill processes by name
for i in {1..10}; do 
  echo "Killing HyDFS processes on VM$i..."
  ssh VM$i "ps aux | grep -E 'hydfs_service|hydfs_server' | grep python | grep -v grep | awk '{print \$2}' | xargs -r kill -9" 2>/dev/null
done

# Method 2: Kill processes using ports 5000, 5002, 5300 (more aggressive)
for i in {1..10}; do 
  echo "Killing processes on ports 5000/5002/5300 on VM$i..."
  ssh VM$i "lsof -ti :5000 | xargs -r kill -9 2>/dev/null; lsof -ti :5002 | xargs -r kill -9 2>/dev/null; lsof -ti :5300 | xargs -r kill -9 2>/dev/null" 2>/dev/null
done

# Wait for cleanup
sleep 2

# Verify cleanup
echo ""
echo "=== Verifying cleanup ==="
for i in {1..10}; do 
  echo -n "VM$i processes: "
  ssh VM$i "pgrep -af 'hydfs'" 2>/dev/null || echo "(clean)"
done

# Check if ports are free
echo ""
echo "=== Checking ports ==="
for i in {1..10}; do 
  echo -n "VM$i: "
  ssh VM$i "lsof -i :5000 2>/dev/null && echo 'Port 5000 BUSY' || echo 'Port 5000 free'" 2>/dev/null
done
```

---

## Phase 0: Prerequisites (Run Once)

### Install Dependencies on All VMs

```bash
for i in {1..10}; do
  echo "Installing on VM$i..."
  ssh VM$i "pip install grpcio grpcio-tools protobuf aiofiles aioconsole pyyaml"
done
```

---

## Phase 1: Start HyDFS (Required Before All Tests)

### Start HyDFS Introducer (VM1 - Run First)

```bash
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.159.39"
```

### Start HyDFS on Workers (VMs 2-10)

```bash
# VM2
ssh VM2 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.95.225"

# VM3
ssh VM3 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.155.40"

# VM4
ssh VM4 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.159.40"

# VM5
ssh VM5 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.95.226"

# VM6
ssh VM6 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.155.41"

# VM7
ssh VM7 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.159.41"

# VM8
ssh VM8 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.95.227"

# VM9
ssh VM9 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.155.42"

# VM10
ssh VM10 "cd ~/mp4_8 && python3.12 hydfs_service.py --port 5000 --introducer 172.22.159.39:5000 --ip 172.22.159.42"
```

### Verify HyDFS Membership

```bash
ssh VM1 "echo 'LIST_MEM' | nc localhost 5002"
# Should show 10 members
```

---

## Phase 2: Upload Datasets (Run Once)

```bash
# Upload Dataset 1 (for Test 0, Test 1, Test 2)
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv"

# Upload Dataset 2 (for Test 3)
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset2.csv dataset2.csv"
```

---

## Test 0: Pre-test (Identity Operator - Basic Functionality) [0%]

### Parameters
- **Pattern:** N/A (Identity operator)
- **Dataset:** `dataset1.csv`
- **Output:** `output_test0`
- **Exactly-once:** `true`
- **Autoscaling:** `false`
- **INPUT_RATE:** `100`

### Start Leader (VM1)

**Note:** Use escaped quotes `\"` when running via SSH from local machine. If already SSH'd into VM, use regular quotes `"`.

**Example Command (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 1 3 op_identity.py None dataset1.csv output_test0 true false 100"
```

**Example Command (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 1 3 op_identity.py None dataset1.csv output_test0 true false 100
```

**Configurable Template (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 1 3 op_identity.py None <DATASET> <OUTPUT_FILE> true false <INPUT_RATE>"
```

**Configurable Template (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 1 3 op_identity.py None <DATASET> <OUTPUT_FILE> true false <INPUT_RATE>
```

**Parameters to Replace:**
- `<DATASET>` - Dataset filename (e.g., `dataset1.csv`)
- `<OUTPUT_FILE>` - Output filename (e.g., `output_test0`)
- `<INPUT_RATE>` - Input rate in tuples/sec (e.g., `100`)

### Start Workers (VMs 2-10)

```bash
# Use the worker startup script
bash ./scripts/start_rainstorm_workers.sh

# OR manually (SSH into each VM, then run the python3.12 command):
# VM2
ssh VM2
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.95.225 --hydfs_mp2_port 5000

# VM3
ssh VM3
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.155.40 --hydfs_mp2_port 5000

# VM4
ssh VM4
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.40 --hydfs_mp2_port 5000

# VM5
ssh VM5
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.95.226 --hydfs_mp2_port 5000

# VM6
ssh VM6
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.155.41 --hydfs_mp2_port 5000

# VM7
ssh VM7
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.41 --hydfs_mp2_port 5000

# VM8
ssh VM8
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.95.227 --hydfs_mp2_port 5000

# VM9
ssh VM9
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.155.42 --hydfs_mp2_port 5000

# VM10
ssh VM10
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.42 --hydfs_mp2_port 5000
```

### Start Execution
In Leader console (VM1), type: `start`

### Verification Commands

```bash
# Get output from HyDFS
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get output_test0 ./outputs/test0_output.txt"

# Check line count (should match dataset1.csv line count)
ssh VM1 "wc -l ~/mp4_8/outputs/test0_output.txt ~/mp4_8/dataset/dataset1.csv"

# Verify content matches (order may differ)
ssh VM1 "cd ~/mp4_8 && sort dataset/dataset1.csv > /tmp/sorted_original.txt && sort ./outputs/test0_output.txt > /tmp/sorted_output.txt && diff /tmp/sorted_original.txt /tmp/sorted_output.txt"
# No output = files are identical (just different order) ✅
```

---

## Test 1: Filter & Count (Correctness and Performance) [20%]

### Parameters
- **Pattern:** `Sign` (TA will provide - configurable)
- **Column:** `2` (0-indexed, TA will provide - configurable)
- **Dataset:** `dataset1.csv`
- **Output:** `output_test1`
- **Exactly-once:** `true`
- **Autoscaling:** `false`
- **INPUT_RATE:** `100`

### Start Leader (VM1)

**Note:** Use escaped quotes `\"` when running via SSH from local machine. If already SSH'd into VM, use regular quotes `"`.

**Example Command (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py \"Sign,2\" op_count.py \"None\" dataset1.csv output_test1 true false 100"
```

**Example Command (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "D3-1,6" op_count.py "None" dataset1.csv outputv2_test2 true false 100
```

**Configurable Template (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py \"<PATTERN>,<COLUMN>\" op_count.py \"None\" <DATASET> <OUTPUT_FILE> true false <INPUT_RATE>"
```

**Configurable Template (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "<PATTERN>,<COLUMN>" op_count.py "None" <DATASET> <OUTPUT_FILE> true false <INPUT_RATE>
```

**Parameters to Replace:**
- `<PATTERN>` - Filter pattern (case-sensitive, e.g., `Sign`)
- `<COLUMN>` - Column index (0-indexed) for grouping (e.g., `2`)
- `<DATASET>` - Dataset filename (e.g., `dataset1.csv`)
- `<OUTPUT_FILE>` - Output filename (e.g., `output_test1`)
- `<INPUT_RATE>` - Input rate in tuples/sec (e.g., `100`)

### Start Workers
Same as Test 0 (use script or manual commands above)

### Start Execution
In Leader console, type: `start`

### Verification Commands

```bash
# Get output from HyDFS
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get outputv2_test1 ./outputs/outputv3_test1.txt"

# Check line count
ssh VM1 "wc -l ~/mp4_8/outputs/outputv3_test2.txt"

# Show first 20 lines
ssh VM1 "head -20 ~/mp4_8/outputs/outputv3_test1.txt"

# Grep for keywords (TA will provide keywords)
ssh VM1 "grep \"<KEYWORD>\" ~/mp4_8/outputs/test1_output.txt"

# Count occurrences
ssh VM1 "grep -c \"<KEYWORD>\" ~/mp4_8/outputs/test1_output.txt"

# Show unique keys and counts
ssh VM1 "cd ~/mp4_8 && cat ./outputs/test1_output.txt | cut -d',' -f1 | sort | uniq -c | sort -rn | head -20"

# Check for duplicates (should all be '1')
ssh VM1 "cd ~/mp4_8 && sort ./outputs/test1_output.txt | uniq -c | sort -rn | head -10"
```

---

## Test 2: Exactly-Once Under Failure [10%]

### Parameters
- **Same as Test 1** (use same pattern and column)
- **Output:** `output_test2` (different filename)

### Start Leader (VM1)

**Note:** Use escaped quotes `\"` when running via SSH from local machine. If already SSH'd into VM, use regular quotes `"`.

**Example Command (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py \"Sign,2\" op_count.py \"None\" dataset1.csv output_test2 true false 100"
```

**Example Command (if already SSH'd into VM1):**
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "D3-1,6" op_count.py "None" dataset1.csv outputv2_test2 true false 100

```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "Sign,2" op_count.py "None" dataset1.csv output_test2 true false 100
```

**Configurable Template (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py \"<PATTERN>,<COLUMN>\" op_count.py \"None\" <DATASET> <OUTPUT_FILE> true false <INPUT_RATE>"
```

**Configurable Template (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "<PATTERN>,<COLUMN>" op_count.py "None" <DATASET> <OUTPUT_FILE> true false <INPUT_RATE>
```

**Parameters to Replace:**
- `<PATTERN>` - Same pattern as Test 1 (e.g., `Sign`)
- `<COLUMN>` - Same column as Test 1 (e.g., `2`)
- `<DATASET>` - Dataset filename (e.g., `dataset1.csv`)
- `<OUTPUT_FILE>` - Output filename (e.g., `output_test2`)
- `<INPUT_RATE>` - Input rate in tuples/sec (e.g., `100`)

### Start Workers
Same as Test 0

### Start Execution
In Leader console, type: `start`

### Kill a Task (~10 seconds after start)

**Step 1: List tasks in Leader console**
```
list_tasks
```

**Step 2: Kill a stage0 task (NOT source_task or stage1_task)**
```bash
# Replace <VM> and <PID> with values from list_tasks output
ssh <VM> "kill -9 <PID>"
```

**Example:**
```bash
ssh VM3 "kill -9 9340"
```

### Verification Commands

```bash
# Get output from HyDFS
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get outputv2_test2 ./outputs/outputv3_test2.txt"

# Compare with Test 1 (should be identical content, order may differ)
ssh VM1 "cd ~/mp4_8 && diff ./outputs/outputv3_test1.txt ./outputs/outputv3_test2.txt"
# No output = files are identical ✅

# Sorted comparison (should be identical)
ssh VM1 "cd ~/mp4_8 && sort ./outputs/outputv3_test1.txt > /tmp/test1_sorted.txt && sort ./outputs/outputv3_test2.txt > /tmp/test2_sorted.txt && diff /tmp/test1_sorted.txt /tmp/test2_sorted.txt"
# No output = identical content ✅

# Check for duplicates (should be 0)
ssh VM1 "cd ~/mp4_8 && sort ./outputs/outputv3_test2.txt | uniq -d | wc -l"
# Should return: 0

# Show duplicate check (all should be '1')
ssh VM1 "cd ~/mp4_8 && sort ./outputs/outputv3_test2.txt | uniq -c | sort -rn | head -10"
```

---

## Test 3: Autoscaling [15%]

### Parameters
- **Pattern:** `Sign` (TA will provide - configurable)
- **Dataset:** `dataset2.csv`
- **Output:** `output_test3`
- **Exactly-once:** `false`
- **Autoscaling:** `true`
- **INPUT_RATE:** `100` (TA will provide - configurable)
- **LW (Low Watermark):** `100` (TA will provide - configurable)
- **HW (High Watermark):** `200` (TA will provide - configurable)

### Start Leader (VM1)

**Note:** Use escaped quotes `\"` when running via SSH from local machine. If already SSH'd into VM, use regular quotes `"`.

**Example Command (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py \"Sign\" op_transform.py \"None\" dataset2.csv output_test3 false true 100 100 200"
```

**Example Command (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "SIGN_GUIDE" op_transform.py "None" dataset2.csv output_test3 false true 100 10 30
```

**Configurable Template (from local machine via SSH):**
```bash
ssh VM1 "cd ~/mp4_8 && python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py \"<PATTERN>\" op_transform.py \"None\" <DATASET> <OUTPUT_FILE> false true <RATE> <LW> <HW>"
```

**Configurable Template (if already SSH'd into VM1):**
```bash
cd ~/mp4_8
python3.12 rainstorm.py --port 6000 --introducer 172.22.159.39:6000 --ip 172.22.159.39 --hydfs_mp2_port 5000 2 3 op_filter.py "<PATTERN>" op_transform.py "None" <DATASET> <OUTPUT_FILE> false true <RATE> <LW> <HW>
```

**Parameters to Replace:**
- `<PATTERN>` - Filter pattern (e.g., `Sign`)
- `<DATASET>` - Dataset filename (e.g., `dataset2.csv`)
- `<OUTPUT_FILE>` - Output filename (e.g., `output_test3`)
- `<RATE>` - Input rate in tuples/sec (e.g., `100`)
- `<LW>` - Low watermark for scale down (e.g., `100`)
- `<HW>` - High watermark for scale up (e.g., `200`)

### Start Workers
Same as Test 0

### Start Execution
In Leader console, type: `start`

### Monitor Autoscaling
Watch Leader console for messages like:
```
Stage 0 Load 250.00 > HW 200. Scaling Up.
Stage 1 Load 80.00 < LW 100. Scaling Down.
```

Use `list_tasks` to see task count changes.

### Verification Commands

```bash
# Get output from HyDFS
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get output_test3 ./outputs/test3_output.txt"

# Check line count
ssh VM1 "wc -l ~/mp4_8/outputs/test3_output.txt"

# Show first 10 lines (should be first 3 fields of CSV)
ssh VM1 "head -10 ~/mp4_8/outputs/test3_output.txt"

# Check autoscaling events in leader log
ssh VM1 "grep -i 'scale\|load' ~/mp4_8/rainstorm_6000_*.log | tail -20"

# Or check most recent log
ssh VM1 "ls -t ~/mp4_8/rainstorm_6000_*.log | head -1 | xargs cat | grep -i 'scale\|load'"
```

---

## Test 4: Log Files on HyDFS [10%]

### Purpose
Show exactly-once semantics WAL (Write-Ahead Log) files stored on HyDFS.

### Find WAL Files

```bash
# Check local WAL files on worker VMs
for i in {2..8}; do 
  echo "=== VM$i WAL files ===" 
  ssh VM$i "ls -la ~/mp4_8/*_wal.log* 2>/dev/null | head -5" 
done
```

### Get WAL Filename from Task Log

```bash
# Check task log to find WAL filename
ssh VM2 "grep 'WAL' ~/mp4_8/task_source_task_*.log | head -5"
```

### View Local WAL File (Easiest Method)

```bash
# View WAL file for source_task (from Test 1 or Test 2)
ssh VM2 "head -20 ~/mp4_8/task_source_task_*_wal.log.local 2>/dev/null"
```

### Download WAL from HyDFS (If Needed)

```bash
# Replace <RUN_ID> with actual run ID from task logs
# Example: task_source_task_1765214724_wal.log
ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get task_source_task_<RUN_ID>_wal.log ./wal_demo.txt && head -20 ./wal_demo.txt"
```

### Check for Duplicate Rejections

```bash
# Show duplicate rejections in task logs
ssh VM2 "grep -i 'duplicate' ~/mp4_8/task_*.log 2>/dev/null | head -10"
```

### WAL File Format Explanation

```
WAL_HEADER_START          ← Header marking start of WAL
source_task_0             ← Tuple ID for line 0
source_task_1             ← Tuple ID for line 1
source_task_2             ← Tuple ID for line 2
...
```

**Each line represents a tuple ID that has been processed.**

---

## Quick Reference: Configurable Parameters

### Test 1 & Test 2 Parameters

| Parameter | Description | Example |
|-----------|-------------|---------|
| `<PATTERN>` | Filter pattern (case-sensitive) | `Sign` |
| `<COLUMN>` | Column index (0-indexed) for grouping | `2` |
| `<KEYWORD>` | Keyword to grep in output | `R7-201P` |

### Test 3 Parameters

| Parameter | Description | Example |
|-----------|-------------|---------|
| `<PATTERN>` | Filter pattern | `Sign` |
| `<RATE>` | Input rate (tuples/sec) | `100` |
| `<LW>` | Low watermark (scale down threshold) | `100` |
| `<HW>` | High watermark (scale up threshold) | `200` |

---

## Leader Console Commands

While Leader is running, you can type these commands:

| Command | Description |
|---------|-------------|
| `start` | Start task execution |
| `list_tasks` | Show all tasks with VM, PID, Op, Log |
| `list_workers` | Show all worker nodes |
| `kill_task <VM> <PID>` | Kill a specific task (e.g., `kill_task 172.22.155.40:6000 12345`) |

---

## Troubleshooting

### If cleanup doesn't work:

```bash
# Nuclear option - kill by PID directly
for i in {1..10}; do 
  ssh VM$i "ps aux | grep -E 'rainstorm|task_manager' | grep python | grep -v grep | awk '{print \$2}' | xargs -r kill -9" 2>/dev/null
done
```

### If workers don't join:

1. Check HyDFS is running: `ssh VM1 "echo 'LIST_MEM' | nc localhost 5002"`
2. Check workers are running: `ssh VM2 "ps aux | grep rainstorm"`
3. Wait 5-10 seconds after starting workers before typing `start`

### If output file is empty:

1. Check dataset is uploaded: `ssh VM1 "cd ~/mp4_8 && python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv /tmp/check.txt && wc -l /tmp/check.txt"`
2. Check pattern matches: `ssh VM1 "grep -c '<PATTERN>' ~/mp4_8/dataset/dataset1.csv"`

---

## Notes

- **Always run cleanup before each test** to avoid stale processes
- **Wait 5-10 seconds** after starting workers before typing `start`
- **Use `list_tasks` BEFORE `start`** to see task assignments
- **Test 2:** Kill a `stage0_task*` (filter task), NOT source or stateful tasks
- **Test 3:** Watch Leader console for autoscaling messages
- **Test 4:** WAL files are stored both locally (`*_wal.log.local`) and on HyDFS (`*_wal.log`)

---

**End of Demo Test Command Sheet**

