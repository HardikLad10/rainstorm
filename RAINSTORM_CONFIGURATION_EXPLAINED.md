# RainStorm Configuration Explained

## How Configuration Works

### All Parameters Are Set in `run_test1_leader.py`

The `run_test1_leader.py` script contains **ALL** the configuration parameters:

```python
# --- CONFIGURABLE PARAMETERS ---
PATTERN_A = "Sim"              # Filter pattern (what to search for)
KEY_COL = "3"                  # Column index for grouping (0-indexed)
FILTER_ARGS = f"{PATTERN_A},{KEY_COL}"  # "Sim,3"
INPUT_RATE = "100"             # Tuples per second
EXACTLY_ONCE = "True"          # Enable exactly-once semantics
AUTOSCALE = "False"            # Disable autoscaling
LW = "0"                       # Low watermark (not used if autoscale=False)
HW = "0"                       # High watermark (not used if autoscale=False)
SRC_FILE = "dataset1.csv"      # Input file in HyDFS
DEST_FILE = "app1_result"      # Output file in HyDFS
HYDFS_PORT = "5000"            # HyDFS MP2 port
```

### How It's Passed to RainStorm

The script constructs the full command:

```python
cmd = [
    "rainstorm.py",
    "--",                      # Separator
    "2",                       # N Stages (configured here)
    "3",                       # N Tasks per stage (configured here)
    "op_filter.py", FILTER_ARGS,  # Stage 1: Filter with "Sim,3"
    "op_count.py", "None",     # Stage 2: Count (no extra args)
    SRC_FILE,                  # dataset1.csv
    DEST_FILE,                 # app1_result
    EXACTLY_ONCE,              # True
    AUTOSCALE,                 # False
    INPUT_RATE,                # 100
    LW,                        # 0
    HW                         # 0
]
```

---

## How Filter and Count Are Invoked

### Stage 1: Filter (`op_filter.py`)

**Configuration:**
- Operator: `op_filter.py`
- Arguments: `"Sim,3"` (pattern="Sim", column_index=3)

**What it does:**
1. Receives tuples from source task: `(filename:linenumber, line_content)`
2. Checks if line contains pattern "Sim" (case-sensitive)
3. If match found, extracts key from column 3 (0-indexed, so 4th column)
4. Outputs: `(extracted_key, line_content)`

**Example:**
- Input: `("dataset1.csv:0", "Movie,Sim,Action,2024")`
- Filter checks: Does "Movie,Sim,Action,2024" contain "Sim"? **Yes**
- Extract column 3: "2024"
- Output: `("2024", "Movie,Sim,Action,2024")`

### Stage 2: Count (`op_count.py`)

**Configuration:**
- Operator: `op_count.py`
- Arguments: `"None"` (no extra args needed)

**What it does:**
1. Receives tuples from filter stage: `(key, value)`
2. Maintains a counter per key (stateful operator)
3. Increments count for each tuple with that key
4. Outputs: `(key, count)` where count is the number of times that key appeared

**Example:**
- Input: `("2024", "Movie,Sim,Action,2024")`
- Count increments: `counts["2024"] = 1`
- Output: `("2024", "1")`

- Next input: `("2024", "Another,Sim,Movie,2024")`
- Count increments: `counts["2024"] = 2`
- Output: `("2024", "2")`

---

## Configuration Flow Diagram

```
run_test1_leader.py
    |
    | (Sets all parameters)
    |
    v
rainstorm.py (Leader)
    |
    | (Parses arguments)
    | - n_stages = 2
    | - n_tasks = 3
    | - ops = [("op_filter.py", "Sim,3"), ("op_count.py", "None")]
    | - exactly_once = True
    | - input_rate = 100
    |
    v
schedule_tasks()
    |
    | (Assigns tasks to workers)
    |
    v
TaskManager (on each worker)
    |
    | (Receives assignment)
    | - stage_id, op_exe, op_args
    |
    v
load_operator(op_exe)
    |
    | (Loads Python module)
    | - op_filter.py -> filter module
    | - op_count.py -> count module
    |
    v
operator.process(key, value, op_args)
    |
    | (Calls user-defined function)
    | - op_filter.py: process(key, value, "Sim,3")
    | - op_count.py: process(key, value, "None")
    |
    v
Output tuples to next stage
```

---

## Parameter Breakdown

### 1. Number of Stages (`n_stages = 2`)
- **Stage 0**: Filter (op_filter.py)
- **Stage 1**: Count (op_count.py)

### 2. Number of Tasks (`n_tasks = 3`)
- **3 tasks per stage** = 6 total tasks (plus 1 source task = 7 tasks)
- Tasks are distributed across workers

### 3. Exactly-Once Semantics (`exactly_once = True`)
- **Enabled**: Each tuple processed exactly once
- **How**: Uses WAL logs in HyDFS to track processed tuples
- **Required for**: Test 2 (failure tolerance)

### 4. Autoscaling (`autoscale = False`)
- **Disabled**: Number of tasks stays constant
- **If enabled**: Tasks added/removed based on load (Test 3)

### 5. Input Rate (`input_rate = 100`)
- **100 tuples/second**: Source task reads at this rate
- **Rate limiting**: `time.sleep(1.0 / input_rate)` between tuples

### 6. Filter Pattern (`PATTERN_A = "Sim"`)
- **What to search for**: Case-sensitive string "Sim"
- **Where**: In the line content

### 7. Key Column (`KEY_COL = "3"`)
- **Which column**: 0-indexed, so column 3 = 4th column
- **Used for**: Grouping in count stage

---

## Why Your Partner's Local Test Worked

**Possible reasons:**
1. **Local file available**: Source task fell back to local file (which exists locally)
2. **Different HyDFS setup**: Local test might not have used HyDFS
3. **Membership ready**: HyDFS membership was available immediately
4. **File path correct**: Local file path matched exactly

**Your distributed setup:**
- HyDFS membership takes time to propagate
- File must be downloaded from HyDFS (or local fallback)
- Network delays between VMs

---

## Current Issues and Fixes

### Issue 1: "Error: Operator file None not found"
**Root Cause**: Source task tried to load operator "None"
**Fix**: Skip operator loading for source tasks (stage_id == -1)

### Issue 2: "HyDFS Get failed"
**Root Cause**: 
- Membership not ready when source task starts
- Or file path issue
**Fix**: 
- Added timeout and better error messages
- Added fallback to local file and dataset/ directory
- Better logging

### Issue 3: read=0, proc=0
**Root Cause**: Source task can't read file, so no data flows
**Fix**: Improved error handling and fallback paths

### Issue 4: list_tasks/list_workers commands
**Fix**: 
- `list_tasks` now shows formatted output
- Added `list_workers` command
- Both work in Leader console

---

## Exact Commands for Leader Console

Once you're at the `Leader>` prompt:

```
list_tasks      # Show all tasks with VM, PID, Op, Log file
list_workers    # Show all worker nodes
start           # Schedule and start tasks
kill_task <VM> <PID>  # Kill a specific task
exit            # Stop leader
```

**Example:**
```
Leader> list_tasks
=== Task List ===
source_task:
  VM=fa25-cs425-8902.cs.illinois.edu:6000, Port=40000, PID=33046, Op=Source, Log=task_source_task_1765142486.log
stage0_task0:
  VM=fa25-cs425-8903.cs.illinois.edu:6000, Port=40001, PID=33177, Op=op_filter.py, Log=task_stage0_task0_1765142486.log
...
==================

Leader> list_workers
=== Worker List ===
Total workers: 9
  1. fa25-cs425-8902.cs.illinois.edu:6000
  2. fa25-cs425-8903.cs.illinois.edu:6000
  ...
==================
```

---

## Next Steps to Debug

1. **Check source task log** (VM2):
   ```bash
   ssh hlad2@fa25-cs425-8902.cs.illinois.edu
   cd ~/mp4
   tail -30 task_source_task_*.log
   ```
   Look for:
   - "Successfully downloaded" or "Reading from local file"
   - Any error messages

2. **Verify file exists in HyDFS**:
   ```bash
   # On VM1
   python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv /tmp/test.csv
   ls -lh /tmp/test.csv
   ```

3. **Check if local file exists** (fallback):
   ```bash
   # On VM2 (where source task runs)
   ls -lh dataset/dataset1.csv
   ls -lh dataset1.csv
   ```

4. **Check membership**:
   ```bash
   # On VM2
   echo "LIST_MEM" | nc localhost 5002
   ```

---

## Summary

- **All configuration is in `run_test1_leader.py`** - you don't need to configure anything manually
- **Filter pattern "Sim" and column 3** are set in the script
- **Exactly-once, autoscale, input rate** are all configured in the script
- **Commands**: Type `list_tasks` and `list_workers` in the Leader console (not as separate commands)
- **The fixes should resolve**: Operator loading error, HyDFS download issues, and improve error messages

