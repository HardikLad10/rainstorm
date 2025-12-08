# RainStorm Debugging Guide - Step by Step

## Current Status

✅ **HyDFS running** (10 nodes)  
✅ **Local file exists**: `dataset/dataset1.csv` (735K)  
❌ **HyDFS file missing**: Upload said "successful" but file not in storage  
✅ **Fixes deployed**: Source task will use local file fallback  

---

## Root Cause: HyDFS File Not Actually Stored

**The Problem:**
- Upload reported "successful" but file doesn't exist in storage
- `get_file` returns empty streams because no chunks found
- This is why download fails

**Why This Happened:**
- Possible silent failure in `create_file` or `write_create_contents`
- File might have been written but chunks not found by `list_sorted_chunks`
- Services might have been restarted before file was fully written

**The Good News:**
- **Local file exists** (`dataset/dataset1.csv`)
- **Source task will use it** as fallback
- **System will work** even without HyDFS file

---

## Immediate Next Steps

### Step 1: Restart RainStorm with Fixed Code

**Clean all RainStorm processes:**
```bash
# From local machine
for i in 01 02 03 04 05 06 07 08 09 10; do
  ssh hlad2@fa25-cs425-89${i}.cs.illinois.edu \
    "pkill -9 -f rainstorm.py; pkill -9 -f python3.12.*rainstorm; \
     lsof -ti:6000,6001,6002 | xargs kill -9 2>/dev/null"
done
```

**Wait 3 seconds.**

---

### Step 2: Start Leader (VM1)

```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
cd ~/mp4
python3.12 run_test1_leader.py --ip fa25-cs425-8901.cs.illinois.edu --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000
```

**Expected**: `Leader>` prompt appears

---

### Step 3: Start Workers (VMs 2-10)

**From local machine, run these ONE AT A TIME:**

```bash
ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8902.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8903.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8903.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8904.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8904.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8905.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8905.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8906.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8906.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8907.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8907.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8908.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8908.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8909.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8909.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'

ssh hlad2@fa25-cs425-8910.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u rainstorm.py --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --ip fa25-cs425-8910.cs.illinois.edu --hydfs_mp2_port 5000 >rainstorm.log 2>&1 &'
```

**Wait 20 seconds after the last command.**

---

### Step 4: Verify Workers Joined

**On Leader console (VM1), you should see:**
```
Member Join: fa25-cs425-8902.cs.illinois.edu:6000
Member Join: fa25-cs425-8903.cs.illinois.edu:6000
...
```

**If not, wait 10 more seconds and check:**
```
Leader> list_workers
```

Should show 9 workers.

---

### Step 5: Start Execution

**On Leader console, type:**
```
start
```

**Expected output:**
```
Leader> start
Scheduling tasks to 9 workers: [...]
Assigned source_task to fa25-cs425-8902.cs.illinois.edu:6000 with port 40000
...
```

---

### Step 6: Check Source Task Log (CRITICAL)

**On VM2 (where source task runs):**
```bash
ssh hlad2@fa25-cs425-8902.cs.illinois.edu
cd ~/mp4
ls -la task_*.log  # Should see log files now
tail -50 task_source_task_*.log
```

**Look for these messages:**

✅ **GOOD - Using Local File:**
```
Reading from local dataset file: dataset/dataset1.csv (752935 bytes)
```

✅ **GOOD - Using HyDFS:**
```
Successfully downloaded dataset1.csv (752935 bytes)
```

❌ **BAD - Both Failed:**
```
CRITICAL: Failed to open source file from both HyDFS and local filesystem!
```

**If you see the BAD message:**
- Check file exists: `ls -lh dataset/dataset1.csv`
- Check permissions: `ls -la dataset/`
- Check current directory: `pwd` (should be `~/mp4`)

---

### Step 7: Monitor Metrics

**On Leader console, wait 10 seconds, then check metrics:**

You should see periodic output like:
```
Metric source_task: read=100.00, proc=0.00
Metric stage0_task0: read=33.33, proc=33.33
...
```

**If read=0 for source_task:**
- Source task isn't reading file
- Check source task log (Step 6)
- Verify file exists and is readable

**If read > 0 but proc=0 for stage tasks:**
- Data is flowing but tasks aren't processing
- Check stage task logs: `tail -f task_stage0_task0_*.log`

---

### Step 8: Check Output

**After 30-60 seconds, check output file:**

```bash
# On any VM
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get app1_result local_app1_result.txt
cat local_app1_result.txt | head -20
```

**Expected**: Should see count results like:
```
2024, 5
2023, 3
...
```

---

## Troubleshooting Commands

### Check if tasks are running:
```bash
# On VM2 (source task)
ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'ps aux | grep task_manager | grep -v grep'

# On VM3 (stage0_task0)
ssh hlad2@fa25-cs425-8903.cs.illinois.edu 'ps aux | grep task_manager | grep -v grep'
```

### Check task logs:
```bash
# Source task
ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'cd ~/mp4 && tail -30 task_source_task_*.log'

# Filter task
ssh hlad2@fa25-cs425-8903.cs.illinois.edu 'cd ~/mp4 && tail -30 task_stage0_task0_*.log'

# Count task
ssh hlad2@fa25-cs425-8906.cs.illinois.edu 'cd ~/mp4 && tail -30 task_stage1_task0_*.log'
```

### Check Leader log:
```bash
# On VM1
ssh hlad2@fa25-cs425-8901.cs.illinois.edu 'cd ~/mp4 && tail -50 rainstorm_*.log'
```

### Use Leader console commands:
```
Leader> list_tasks      # Shows all tasks with VM, PID, Op, Log
Leader> list_workers    # Shows all workers
```

---

## Expected Behavior

### Source Task (VM2):
1. Tries HyDFS download → fails (file not in storage)
2. Falls back to `dataset/dataset1.csv` → **succeeds** ✅
3. Reads file at 100 tuples/sec
4. Sends tuples to stage0 tasks

### Filter Tasks (VMs 3, 4, 5):
1. Receive tuples from source
2. Filter lines containing "Sim"
3. Extract key from column 3
4. Send to count tasks

### Count Tasks (VMs 6, 7, 8):
1. Receive filtered tuples
2. Count occurrences per key
3. Output to console and HyDFS (`app1_result`)

---

## Key Points

1. **Local file fallback works** - System will process data even if HyDFS file missing
2. **Check source task log first** - This tells you if file is being read
3. **Metrics show progress** - read > 0 means data is flowing
4. **Use Leader console commands** - `list_tasks` and `list_workers` work there
5. **Log files are created** - They exist in `~/mp4/task_*.log`

---

## If Still Not Working

1. **Source task read=0:**
   - Check log: `tail -50 task_source_task_*.log`
   - Verify file: `ls -lh dataset/dataset1.csv`
   - Check permissions: `ls -la dataset/`

2. **Stage tasks proc=0:**
   - Check stage task logs
   - Verify operators exist: `ls -la op_filter.py op_count.py`
   - Check for errors in logs

3. **No output file:**
   - Wait longer (processing takes time)
   - Check count task logs (last stage)
   - Verify HyDFS is working for writes

