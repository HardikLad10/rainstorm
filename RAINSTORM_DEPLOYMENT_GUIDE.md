# RainStorm Deployment Guide - Step by Step

## Prerequisites

✅ **HyDFS is running** on all 10 VMs (Phase 1 complete)  
✅ **Dataset1.csv is uploaded** to HyDFS (Phase 2 complete)  
✅ **All nodes are in membership** (verify with `echo "LIST_MEM" | nc localhost 5002` on VM1)

---

## Phase 3: RainStorm Deployment

### Step 1: Clean RainStorm Ports (CRITICAL - Do this first!)

**Run from your LOCAL machine:**

```bash
# Kill any existing RainStorm processes and free ports 6000, 6001, 6002
for i in 01 02 03 04 05 06 07 08 09 10; do
  ssh hlad2@fa25-cs425-89${i}.cs.illinois.edu \
    "pkill -9 -f rainstorm.py; pkill -9 -f python3.12.*rainstorm; \
     lsof -ti:6000 2>/dev/null | xargs kill -9 2>/dev/null; \
     lsof -ti:6001 2>/dev/null | xargs kill -9 2>/dev/null; \
     lsof -ti:6002 2>/dev/null | xargs kill -9 2>/dev/null; \
     sleep 1; echo 'VM${i} cleaned'"
done
```

**Wait 3 seconds after all commands complete.**

---

### Step 2: Start RainStorm Leader (VM1)

**SSH into VM1:**
```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
```

**On VM1, verify port is free:**
```bash
cd ~/mp4
lsof -ti:6000 && echo "Port 6000 in use!" || echo "Port 6000 is free"
lsof -ti:6001 && echo "Port 6001 in use!" || echo "Port 6001 is free"
```

**Start the Leader:**
```bash
cd ~/mp4
python3.12 run_test1_leader.py --ip fa25-cs425-8901.cs.illinois.edu --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000
```

**Expected Output:**
```
Executing Command:
python3.12 rainstorm.py --ip fa25-cs425-8901.cs.illinois.edu --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000 --hydfs_mp2_port 5000 -- 2 3 op_filter.py Sim,3 op_count.py None dataset1.csv app1_result True False 100 0 0

Starting Leader... (Remember to type 'start' in the leader console once workers are ready)
Starting RainStorm Leader on fa25-cs425-8901.cs.illinois.edu:6000
RUN START: stages=2, tasks_per_stage=3, src=dataset1.csv, dest=app1_result
Waiting for workers...
  -> Start workers on VMs 2-10, then type 'start' in this console
Leader> 
```

**IMPORTANT:** The Leader will show a `Leader>` prompt and wait. **DO NOT type 'start' yet!** First start all workers.

---

### Step 3: Start RainStorm Workers (VMs 2-10)

**From your LOCAL machine, run these commands ONE AT A TIME:**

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

**Wait 15 seconds after starting the last worker.**

---

### Step 4: Verify Workers Joined

**On the Leader console (VM1), you should see:**
```
Member Join: fa25-cs425-8902.cs.illinois.edu:6000
Member Join: fa25-cs425-8903.cs.illinois.edu:6000
...
Member Join: fa25-cs425-8910.cs.illinois.edu:6000
```

**If you don't see join messages:**
- Wait another 10 seconds (membership propagation takes time)
- Check worker logs: `ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'tail -20 ~/mp4/rainstorm.log'`
- Verify processes are running: `ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'ps aux | grep rainstorm | grep -v grep'`

---

### Step 5: Start Execution

**On the Leader console (VM1), type:**
```
start
```

**Expected Output:**
```
Leader> start
Scheduling tasks...
Task scheduled: source_task on fa25-cs425-8902.cs.illinois.edu:6000
Task scheduled: stage0_task0 on fa25-cs425-8903.cs.illinois.edu:6000
...
Tasks scheduled. Processing started.
```

**The system will now:**
1. Read `dataset1.csv` from HyDFS
2. Filter lines containing "Sim" (pattern from column 3)
3. Count occurrences by key
4. Write results to `app1_result` in HyDFS
5. Output results to console

---

### Step 6: Monitor Progress

**On Leader console, you can use commands:**
```
list_tasks    # Show all tasks and their status
list_workers  # Show all workers
```

**Check task logs on workers:**
```bash
# Example: Check task log on VM2
ssh hlad2@fa25-cs425-8902.cs.illinois.edu
cd ~/mp4
ls -la task_*.log  # Should see task log files
tail -f task_*.log  # Watch task output
```

**Check output file in HyDFS:**
```bash
# On any VM
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get app1_result local_app1_result.txt
cat local_app1_result.txt
```

---

### Step 7: Stop RainStorm

**On Leader console, type:**
```
exit
```

**Or kill all processes:**
```bash
# From local machine
for i in 01 02 03 04 05 06 07 08 09 10; do
  ssh hlad2@fa25-cs425-89${i}.cs.illinois.edu 'pkill -9 -f rainstorm.py'
done
```

---

## Troubleshooting

### Problem: Leader shows "Address already in use"
**Solution:** Port 6000 or 6001 is in use. Run Step 1 (clean ports) again.

### Problem: Workers don't join
**Solution:**
1. Check worker logs: `tail -20 ~/mp4/rainstorm.log`
2. Verify processes are running: `ps aux | grep rainstorm | grep -v grep`
3. Check for port conflicts: `lsof -ti:6000`
4. Wait longer (membership propagation takes 10-20 seconds)

### Problem: "No alive workers found" when typing 'start'
**Solution:**
1. Wait 20 seconds after starting all workers
2. Check membership on leader: Look for "Member Join" messages
3. Verify workers are actually running: `ps aux | grep rainstorm`

### Problem: Tasks not processing
**Solution:**
1. Check task logs: `tail -f ~/mp4/task_*.log`
2. Verify HyDFS file exists: `python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv /tmp/test.csv`
3. Check leader logs: Look for error messages

---

## Key Points

1. **Always clean ports first** - Prevents "Address already in use" errors
2. **Start Leader BEFORE workers** - Leader must be ready to accept joins
3. **Wait for workers to join** - Don't type 'start' until you see join messages
4. **Use correct ports** - RainStorm uses 6000 (MP2), 6001 (Leader), 6002 (Control)
5. **Check logs if issues** - `tail -20 ~/mp4/rainstorm.log` on each VM

---

## Quick Command Reference

```bash
# Clean all RainStorm processes
for i in 01 02 03 04 05 06 07 08 09 10; do
  ssh hlad2@fa25-cs425-89${i}.cs.illinois.edu 'pkill -9 -f rainstorm.py; lsof -ti:6000,6001,6002 | xargs kill -9 2>/dev/null'
done

# Start Leader (VM1)
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
cd ~/mp4
python3.12 run_test1_leader.py --ip fa25-cs425-8901.cs.illinois.edu --port 6000 --introducer fa25-cs425-8901.cs.illinois.edu:6000

# Start Workers (from local machine)
# Copy commands from Step 3 above

# Check membership (on Leader console)
list_workers

# Start execution (on Leader console)
start
```

