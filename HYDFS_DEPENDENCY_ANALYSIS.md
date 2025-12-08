# HyDFS Dependency Analysis for RainStorm

## Question: Is RainStorm dependent on HyDFS?

**Answer: Partially dependent - HyDFS is required for output and exactly-once semantics, but input can be from local files.**

---

## Detailed Analysis

### 1. Input Files (HyDFS is OPTIONAL)

**From ProgramTestingRequirements.md (Line 13):**
> `hydfs_src_directory` will be the dataset filename on HyDFS. Please ensure it is loaded into HyDFS. **Alternatively, you can place the file on the local file system of all VMs and let the Source read from the local file system.**

**From task_manager.py (source_loop):**
```python
# Try HyDFS first
if self.dfs_client.get(self.hydfs_src, local_src):
    with open(local_src, 'r') as f:
        self.read_file_loop(f)
else:
    # Fallback to local file
    if os.path.exists(self.hydfs_src):
        with open(self.hydfs_src, 'r') as f:
            self.read_file_loop(f)
```

**Conclusion**: 
- ✅ **HyDFS is OPTIONAL for input**
- ✅ Source task tries HyDFS first, falls back to local file if HyDFS fails
- ✅ You can place dataset on local filesystem of all VMs as alternative

---

### 2. Output Files (HyDFS is REQUIRED)

**From ProgramTestingRequirements.md (Lines 67-70):**
> **Check 1:** Output should be written continuously to the output file on HyDFS. We will check for continuous output by:
> 1. Monitoring the task's local log file.
> 2. Viewing the content of the output file on HyDFS.

**From ProgramDesignSpecification.md (Line 9):**
> The stream from the final stage must be (continuously) output to the console and **appended to a single output file in HyDFS**.

**From task_manager.py (process_loop - Sink Logic):**
```python
# Sink Logic (Last Stage)
for res_key, res_val in results:
    print(f"Output: {res_key}, {res_val}")  # Console
    # Append to HyDFS file
    self.dfs_client.append(self.hydfs_dest, content_bytes=val_str.encode('utf-8'))
```

**Conclusion**:
- ❌ **HyDFS is REQUIRED for output**
- ❌ Output must be written to HyDFS (not just local file)
- ❌ Demo tests check output file on HyDFS

---

### 3. Exactly-Once Semantics (HyDFS is REQUIRED)

**From ProgramTestingRequirements.md (Lines 89-93):**
> **Test 4 (Log Files on HyDFS) [10%]:**
> 1. For one task in Application 1, show the contents of the log file on HyDFS related to exactly-once semantics (not the task's local log).
> 2. Some questions we might ask:
>    1. *How does the system track records processed so far?*
>    2. *How is the underlying HyDFS used to discard duplicates?*

**From ProgramDesignSpecification.md (Line 40):**
> To support exactly-once semantics across task failures and restarts, each task must persist the above tracking information; in other words, each task maintains its own **append-only log file** in HyDFS to record this tracking information.

**From task_manager.py:**
```python
self.hydfs_log_file = f"task_{self.task_id}_wal.log"  # WAL on HyDFS

# Replay WAL if exactly_once
if self.exactly_once:
    self.replay_wal()  # Reads from HyDFS
    
def replay_wal(self):
    data = self.dfs_client.get_to_memory(self.hydfs_log_file)  # Read from HyDFS
```

**Conclusion**:
- ❌ **HyDFS is REQUIRED for exactly-once semantics**
- ❌ Each task maintains a WAL (Write-Ahead Log) in HyDFS
- ❌ WAL tracks processed tuples and acks for duplicate detection
- ❌ Demo tests require showing WAL files on HyDFS

---

## Summary Table

| Component | HyDFS Required? | Purpose |
|-----------|----------------|---------|
| **Input Dataset** | ⚠️ Optional | Can use local file as fallback |
| **Output File** | ✅ **REQUIRED** | Must write to HyDFS (demo requirement) |
| **WAL Logs (Exactly-Once)** | ✅ **REQUIRED** | Tracks processed tuples, required for Test 4 |
| **Task State** | ✅ **REQUIRED** | Persisted in HyDFS for failure recovery |

---

## Conceptual Understanding

### Why HyDFS for Output?
1. **Distributed Access**: Output file must be accessible from any VM
2. **Demo Requirement**: TAs check output file on HyDFS (Test 1, Check 1)
3. **Replication**: Ensures output is not lost if a VM fails

### Why HyDFS for WAL Logs?
1. **Exactly-Once Semantics**: Each task tracks:
   - Which tuples it has processed
   - Which tuples downstream has acked
2. **Failure Recovery**: When a task restarts, it reads WAL from HyDFS to:
   - Know which tuples were already processed (avoid duplicates)
   - Know which tuples were acked (avoid reprocessing)
3. **Demo Requirement**: Test 4 requires showing WAL files on HyDFS

### Why Input Can Be Local?
1. **Flexibility**: Allows testing without HyDFS if needed
2. **Performance**: Local file read is faster than HyDFS download
3. **Fallback**: If HyDFS fails, system can still work with local files

---

## Practical Implications

### For Your Current Setup:
1. ✅ **You've already uploaded dataset1.csv to HyDFS** - Good!
2. ✅ **Source task will download from HyDFS** (or use local if HyDFS fails)
3. ✅ **Output will be written to `app1_result` in HyDFS**
4. ✅ **WAL logs will be written to `task_*_wal.log` in HyDFS**

### For Demo:
- **Input**: Can use HyDFS (recommended) or local file
- **Output**: **MUST be in HyDFS** (Test 1 requirement)
- **WAL**: **MUST be in HyDFS** (Test 4 requirement)

---

## Answer to Your Question

> "Is HyDFS only important for downloading the dataset file to the local dir?"

**No!** HyDFS is used for:
1. **Input** (optional - can use local file)
2. **Output** (required - must write to HyDFS)
3. **WAL Logs** (required - for exactly-once semantics)

**So HyDFS is critical for RainStorm to work correctly, especially for:**
- Writing output (required by demo)
- Exactly-once semantics (required by Test 2 and Test 4)

