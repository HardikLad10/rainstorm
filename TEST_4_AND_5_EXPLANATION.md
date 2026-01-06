# Test 4 & Test 5: Detailed Code Explanation

This document explains how the RainStorm system implements exactly-once semantics (Test 4) and demonstrates that it's a generic, non-hardcoded system (Test 5).

---

## Test 4: Log Files on HyDFS [10%]

### Overview
Test 4 requires you to show and explain the Write-Ahead Log (WAL) files stored on HyDFS that enable exactly-once semantics. You need to be able to answer:
1. How does the system track records it has processed?
2. How is HyDFS used to discard duplicates?

---

## Part 1: How Does the System Track Processed Records?

### The Three-Layer Tracking System

Your system uses **three layers** to track processed records:

#### Layer 1: In-Memory Set (Fast Lookup)
**Location:** `task_manager.py` line 44
```python
self.processed_tuples = set()  # Set of tuple IDs processed
```

**What it does:**
- Stores tuple IDs in memory for **fast duplicate checking**
- When a tuple arrives, the system checks: `if root_id in self.processed_tuples`
- This is **O(1) lookup** - extremely fast!

**Why it exists:**
- Memory is fast, but **volatile** - if the task crashes, this data is lost
- That's why we need Layer 2 and Layer 3...

#### Layer 2: Local WAL File (Backup)
**Location:** `task_manager.py` line 61-62
```python
self.hydfs_log_file = f"task_{self.task_id}_{self.run_id}_wal.log"
self.local_wal_path = f"{self.hydfs_log_file}.local"
```

**What it does:**
- Writes every processed tuple ID to a **local file** on the VM's disk
- File format: One tuple ID per line
- Example: `task_source_task_1765214724_wal.log.local`

**Why it exists:**
- Provides a **local backup** if HyDFS is temporarily unavailable
- Faster than accessing HyDFS for every write
- Acts as a **cache** for the HyDFS WAL

**Code Flow:**
```python
# Line 149-159: When a tuple is processed
def append_wal_entry(self, tuple_id):
    # Write to local file immediately
    self.wal_handle.write(f"{tuple_id}\n")
    self.wal_handle.flush()
    
    # Also add to buffer for HyDFS
    self.wal_buffer.append(tuple_id)
```

#### Layer 3: HyDFS WAL File (Persistent Storage)
**Location:** `task_manager.py` line 161-175
```python
def flush_wal_buffer(self):
    # Get buffered tuple IDs
    entries = list(self.wal_buffer)
    
    # Convert to bytes
    payload = "".join(f"{tid}\n" for tid in entries).encode("utf-8")
    
    # Append to HyDFS file
    ok = self.dfs_client.append(self.hydfs_log_file, content_bytes=payload)
```

**What it does:**
- Stores tuple IDs in **HyDFS** (distributed file system)
- File name: `task_{task_id}_{run_id}_wal.log`
- This file is **replicated across multiple VMs** for durability

**Why it exists:**
- **Survives VM crashes** - even if the VM dies, the WAL is safe on other VMs
- **Survives task restarts** - when task restarts, it can read the WAL to know what was processed
- This is the **source of truth** for exactly-once semantics

### The Complete Flow: How a Tuple Gets Tracked

**Step 1: Tuple Arrives**
```python
# Line 630: Tuple arrives at task
tuple_data = self.input_queue.get(timeout=1)
root_id = tuple_data.get('root_id', tuple_id)
```

**Step 2: Check if Already Processed**
```python
# Line 638: Fast check in memory
if self.exactly_once and root_id in self.processed_tuples:
    self.log(f"Duplicate tuple rejected: {root_id}")
    continue  # Skip duplicate!
```

**Step 3: Mark as Processed (Before Processing!)**
```python
# Line 651-655: Write-Ahead Logging
if self.exactly_once and root_id is not None:
    with self.lock:
        if root_id not in self.processed_tuples:
            self.processed_tuples.add(root_id)      # Layer 1: Memory
            self.append_wal_entry(root_id)          # Layer 2 & 3: Files
```

**Step 4: Process the Tuple**
```python
# Line 657: Now safe to process
results = self.operator.process(tuple_data['key'], tuple_data['value'], self.op_args)
```

**Key Point:** The tuple ID is logged **BEFORE** processing. This is called "Write-Ahead Logging" - we write the log entry first, then process. This ensures that even if the task crashes mid-processing, we know the tuple was "claimed" and shouldn't be reprocessed.

---

## Part 2: How is HyDFS Used to Discard Duplicates?

### The Recovery Process: WAL Replay

When a task **restarts** (after a crash or kill), it needs to know what it already processed. This is where HyDFS comes in.

#### Step 1: Task Restarts
**Location:** `task_manager.py` line 347-348
```python
if self.is_restart:
    self.replay_wal()  # Restore processed_tuples set!
```

#### Step 2: Download WAL from HyDFS
**Location:** `task_manager.py` line 353-390
```python
def replay_wal(self):
    # Try local file first (faster)
    if os.path.exists(self.local_wal_path):
        with open(self.local_wal_path, "r") as f:
            ids = f.read().splitlines()
    else:
        # Download from HyDFS (distributed storage)
        data = self.dfs_client.get_to_memory(self.hydfs_log_file)
        if data:
            ids = data.decode('utf-8').split('\n')
```

**What happens:**
- Task tries to read **local WAL file** first (faster)
- If local file doesn't exist, it **downloads from HyDFS**
- HyDFS ensures the file is available even if the original VM crashed

#### Step 3: Restore Processed Set
```python
# Load all tuple IDs back into memory
for i in ids:
    if i.strip():
        self.processed_tuples.add(i.strip())  # Restore Layer 1!
```

**What this does:**
- Takes all tuple IDs from the WAL file
- Loads them back into the `processed_tuples` set
- Now the task "remembers" what it processed before crashing

#### Step 4: Duplicate Detection Works Again
```python
# Line 638: Now duplicates are automatically rejected
if self.exactly_once and root_id in self.processed_tuples:
    self.log(f"Duplicate tuple rejected: {root_id}")
    continue  # Skip!
```

**The Magic:**
- If a tuple was processed before the crash, its ID is in `processed_tuples`
- When the same tuple arrives again (redelivered), it's **automatically rejected**
- The task sends an ACK but doesn't reprocess → **exactly-once semantics!**

### Visual Example: How Duplicates Are Discarded

```
┌─────────────────────────────────────────────────────────────┐
│                    BEFORE CRASH                              │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Tuple "source_task_42" arrives                             │
│         │                                                    │
│         ▼                                                    │
│  Check processed_tuples: NOT FOUND                          │
│         │                                                    │
│         ▼                                                    │
│  1. Add to processed_tuples: {"source_task_42"}             │
│  2. Write to local WAL: "source_task_42\n"                 │
│  3. Buffer for HyDFS: ["source_task_42"]                    │
│         │                                                    │
│         ▼                                                    │
│  Process tuple → Output results                             │
│         │                                                    │
│         ▼                                                    │
│  HyDFS flush: Append "source_task_42\n" to WAL file         │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                    TASK CRASHES                              │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ❌ VM crashes, memory lost                                 │
│  ✅ Local WAL file: Still on disk                           │
│  ✅ HyDFS WAL file: Replicated on other VMs                 │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                    AFTER RESTART                             │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  1. Task restarts on new VM                                 │
│         │                                                    │
│         ▼                                                    │
│  2. replay_wal() called                                     │
│         │                                                    │
│         ▼                                                    │
│  3. Download WAL from HyDFS                                 │
│     → Reads: "source_task_42\n"                             │
│         │                                                    │
│         ▼                                                    │
│  4. Restore processed_tuples: {"source_task_42"}            │
│         │                                                    │
│         ▼                                                    │
│  5. Tuple "source_task_42" redelivered                      │
│         │                                                    │
│         ▼                                                    │
│  6. Check processed_tuples: FOUND!                          │
│         │                                                    │
│         ▼                                                    │
│  7. Log: "Duplicate tuple rejected: source_task_42"         │
│  8. Send ACK (acknowledge receipt)                          │
│  9. Skip processing → NO DUPLICATE OUTPUT! ✅               │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### Key Points to Explain to TA

1. **HyDFS provides persistence**: The WAL file survives VM crashes because it's replicated across multiple VMs
2. **WAL replay restores state**: On restart, the task downloads the WAL and rebuilds its `processed_tuples` set
3. **Duplicate detection is automatic**: Once state is restored, duplicates are rejected without any special logic
4. **Write-Ahead Logging**: We log **before** processing, so even crashes mid-processing don't cause duplicates

---

## Test 5: Quick Code Walk-Through [5%]

### Overview
Test 5 verifies that your system is **generic** (not hardcoded) and that you can explain your design choices. The TA will ask you to walk through parts of your code.

---

## Part 1: Demonstrating the System is Generic (Not Hardcoded)

### Evidence 1: Dynamic Operator Loading

**Location:** `task_manager.py` line 125-134
```python
def load_operator(self, op_exe):
    # Check if operator file exists
    if not os.path.exists(op_exe):
        self.log(f"Error: Operator file {op_exe} not found")
        return None
        
    # Dynamically load Python module
    spec = importlib.util.spec_from_file_location("operator", op_exe)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```

**What this shows:**
- Operators are **loaded at runtime** from file paths
- No hardcoded operator logic in `task_manager.py`
- Any Python file with a `process(key, value, args)` function can be an operator!

**How to demonstrate:**
- Show that `op_filter.py`, `op_count.py`, `op_transform.py`, `op_identity.py` are all **separate files**
- Show that `task_manager.py` doesn't know what these operators do - it just calls `operator.process()`
- Point out that you can add new operators without modifying `task_manager.py`

### Evidence 2: Generic Operator Interface

**Location:** `task_manager.py` line 657
```python
results = self.operator.process(tuple_data['key'], tuple_data['value'], self.op_args)
```

**What this shows:**
- All operators follow the **same interface**: `process(key, value, args)`
- The task manager doesn't care what the operator does - it just calls `process()`
- Operators return a list of `(key, value)` tuples

**How operators differ:**
- `op_filter.py`: Returns `[]` (empty) if pattern doesn't match, or `[(key, value)]` if it matches
- `op_count.py`: Maintains state (`counts` dictionary), returns `[(key, count)]`
- `op_transform.py`: Transforms the value, returns `[(None, transformed_value)]`
- `op_identity.py`: Returns `[(None, value)]` unchanged

**Key Point:** The task manager doesn't know or care about these differences - it just calls `process()` and handles the results generically!

### Evidence 3: Topology Parsing is Generic

**Location:** `rainstorm.py` line 254-285
```python
def parse_topology(self):
    n_stages = int(self.args.n_stages)
    tasks_per_stage = int(self.args.n_tasks)
    
    ops = []
    current_arg_idx = 0
    for i in range(n_stages):
        op_exe = self.args.ops[current_arg_idx]      # Get operator filename
        op_args = self.args.ops[current_arg_idx+1]   # Get operator arguments
        ops.append((op_exe, op_args))
        current_arg_idx += 2
    
    # Create stages dynamically
    self.stages = []
    for i in range(n_stages):
        stage = {
            'id': i,
            'op_exe': ops[i][0],    # Operator file name
            'op_args': ops[i][1],   # Operator arguments
            'tasks': []
        }
        # Create tasks for this stage
        for j in range(tasks_per_stage):
            task_id = f"stage{i}_task{j}"
            stage['tasks'].append(task_id)
```

**What this shows:**
- The system **parses** the topology from command-line arguments
- Number of stages, tasks per stage, operators - all **configurable**
- No hardcoded "Stage 1 does filter, Stage 2 does count" logic

**Example:**
- Test 1: `2 3 op_filter.py "Sign,2" op_count.py "None"` → 2 stages, filter then count
- Test 3: `2 3 op_filter.py "Sign" op_transform.py "None"` → 2 stages, filter then transform
- Test 0: `1 3 op_identity.py None` → 1 stage, identity operator

**Key Point:** The same code handles all these different topologies!

### Evidence 4: Operator Arguments are Generic

**Location:** `op_filter.py` line 5-18
```python
def process(key, value, args):
    pattern = args
    col_idx = None
    
    # Parse arguments dynamically
    if ',' in args:
        parts = args.rsplit(',', 1)
        if parts[1].strip().isdigit():
            pattern = parts[0]
            col_idx = int(parts[1])
```

**What this shows:**
- Operators **parse their own arguments** - the system doesn't hardcode argument formats
- `op_filter.py` can handle:
  - `"Sign,2"` → Pattern="Sign", Column=2 (for App 1)
  - `"Sign"` → Pattern="Sign", Column=None (for App 2)
- The task manager just passes `args` as a string - the operator interprets it

**Key Point:** Different operators can have completely different argument formats, and the system handles them all!

---

## Part 2: Design Choices You Should Be Able to Explain

### Design Choice 1: Why Write-Ahead Logging (WAL)?

**Question TA might ask:** "Why do you log before processing, not after?"

**Answer:**
- **Crash Safety**: If we log after processing and crash mid-processing, we might reprocess the same tuple
- **Atomicity**: Logging first creates an "intent to process" record
- **Exactly-Once Guarantee**: Even if processing fails, we know the tuple was "claimed" and won't reprocess it

**Code Evidence:** `task_manager.py` line 651-655 - WAL entry is written BEFORE `operator.process()` is called.

### Design Choice 2: Why Three Layers (Memory + Local + HyDFS)?

**Question TA might ask:** "Why not just use HyDFS directly?"

**Answer:**
- **Performance**: Memory lookup is O(1) and instant - checking HyDFS for every tuple would be slow
- **Resilience**: Local file acts as backup if HyDFS is temporarily unavailable
- **Efficiency**: Batch writes to HyDFS (every 1 second) instead of per-tuple writes

**Code Evidence:**
- Line 44: `processed_tuples = set()` - Fast memory lookup
- Line 149-159: `append_wal_entry()` - Writes to local file immediately
- Line 177-180: `wal_flush_loop()` - Batches writes to HyDFS every second

### Design Choice 3: Why Use `root_id` Instead of `tuple_id`?

**Question TA might ask:** "What's the difference between `id` and `root_id`?"

**Answer:**
- **`tuple_id`**: Unique ID for this specific tuple at this stage (e.g., `stage0_task1_42`)
- **`root_id`**: Original ID from the source task (e.g., `source_task_42`)
- **Why `root_id` matters**: For exactly-once, we need to track the **original** tuple, not intermediate versions
- If a tuple goes through multiple stages, we use `root_id` to detect duplicates across the entire pipeline

**Code Evidence:** `task_manager.py` line 632-633
```python
tuple_id = tuple_data.get('id')
root_id = tuple_data.get('root_id', tuple_id)  # Use root_id for duplicate check
```

### Design Choice 4: Why Dynamic Module Loading?

**Question TA might ask:** "Why not import operators directly?"

**Answer:**
- **Flexibility**: Users can write their own operators without modifying core code
- **Testability**: Easy to test with different operators
- **Extensibility**: New operators can be added without recompiling or modifying `task_manager.py`
- **Separation of Concerns**: Task manager handles infrastructure, operators handle business logic

**Code Evidence:** `task_manager.py` line 131-133 uses `importlib` to dynamically load modules.

### Design Choice 5: Why Stateful Operators Use Module-Level Variables?

**Question TA might ask:** "How does `op_count.py` maintain state?"

**Answer:**
- **Module-Level Dictionary**: `counts = {}` at module level (line 10)
- **Why it works**: Python modules are loaded once and cached - the dictionary persists across function calls
- **Alternative considered**: Could use a class, but function-based is simpler for this use case
- **Limitation**: State is per-task, not global across all tasks in a stage (which is correct for distributed processing)

**Code Evidence:** `op_count.py` line 10-22 - `counts` dictionary persists because the module is loaded once.

---

## Part 3: How to Demonstrate Non-Hardcoded Behavior

### Demonstration 1: Show Operator Files are Separate

```bash
# Show that operators are separate files
ls -la op_*.py

# Show that task_manager.py doesn't import them
grep -n "import op_" task_manager.py
# (Should show no results - operators are loaded dynamically!)
```

### Demonstration 2: Show Topology is Configurable

```bash
# Show different topologies use same code
grep -A 5 "parse_topology" rainstorm.py

# Point out: Same function handles:
# - Test 0: 1 stage, identity operator
# - Test 1: 2 stages, filter + count
# - Test 3: 2 stages, filter + transform
```

### Demonstration 3: Show Operator Interface is Generic

```bash
# Show all operators have same function signature
grep -n "def process" op_*.py

# Show task_manager calls them generically
grep -n "operator.process" task_manager.py
```

### Demonstration 4: Show Arguments are Parsed Dynamically

```bash
# Show op_filter.py handles different argument formats
cat op_filter.py | grep -A 10 "if ',' in args"

# Point out: Same operator handles:
# - "Sign,2" → Pattern + Column
# - "Sign" → Pattern only
```

---

## Summary: Key Points for Test 4 & Test 5

### Test 4: WAL Files on HyDFS

**What to show:**
1. WAL file contents (5-10 lines) showing tuple IDs
2. Explain three-layer tracking: Memory → Local File → HyDFS
3. Explain WAL replay on restart
4. Explain how duplicates are automatically rejected

**Key Code Locations:**
- `task_manager.py` line 44: `processed_tuples` set
- `task_manager.py` line 149-159: `append_wal_entry()`
- `task_manager.py` line 161-175: `flush_wal_buffer()` (HyDFS write)
- `task_manager.py` line 353-390: `replay_wal()` (recovery)
- `task_manager.py` line 638-643: Duplicate detection

### Test 5: Code Walk-Through

**What to show:**
1. Dynamic operator loading (`load_operator()`)
2. Generic operator interface (`process(key, value, args)`)
3. Topology parsing (no hardcoded stages)
4. Argument parsing (operators parse their own args)

**Key Code Locations:**
- `task_manager.py` line 125-134: `load_operator()`
- `task_manager.py` line 657: Generic `operator.process()` call
- `rainstorm.py` line 254-285: `parse_topology()`
- `op_filter.py` line 5-18: Dynamic argument parsing

**Design Justifications:**
- WAL before processing → Crash safety
- Three-layer tracking → Performance + Resilience
- `root_id` for tracking → Exactly-once across pipeline
- Dynamic loading → Extensibility
- Module-level state → Simplicity for stateful operators

---

**End of Test 4 & Test 5 Explanation**

