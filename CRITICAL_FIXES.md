# Critical Fixes for HyDFS Deployment

## Problem Analysis

### Problem 1: Introducer Exiting (Exit 1)
**Root Cause**: Port 5000 is already in use. When you run `nohup ... &`, if the process fails immediately, you get `[N]+ Exit 1`.

**Solution**: Always kill existing processes and free the port before starting.

### Problem 2: Workers Exiting Immediately  
**Root Cause**: Same as Problem 1 - port 5000 already bound.

**Solution**: Same cleanup procedure.

### Problem 3: Command Syntax Error
**Root Cause**: The error message shows old syntax (`--ip`, `--introducer`), but current code uses `--hydfs_mp2_port`. This suggests:
- Code wasn't deployed to VM2, OR
- There's a cached `.pyc` file, OR  
- Wrong file is being executed

**Solution**: Ensure code is deployed and use correct syntax.

---

## BULLETPROOF STARTUP PROCEDURE

### Step 1: Clean ALL VMs (CRITICAL - Do this first!)

Run these commands from your LOCAL machine:

```bash
# Kill all processes and free ports on ALL VMs
for i in 01 02 03 04 05 06 07 08 09 10; do
  ssh hlad2@fa25-cs425-89${i}.cs.illinois.edu \
    "pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; \
     lsof -ti:5000 2>/dev/null | xargs kill -9 2>/dev/null; \
     lsof -ti:5002 2>/dev/null | xargs kill -9 2>/dev/null; \
     lsof -ti:5300 2>/dev/null | xargs kill -9 2>/dev/null; \
     sleep 1; echo 'VM${i} cleaned'"
done
```

**Wait 5 seconds after all commands complete.**

---

### Step 2: Deploy Latest Code (Ensure all VMs have correct code)

```bash
cd ~/projects/MP4_3/scripts
./deploy_all.sh
```

**This ensures all VMs have the latest `hydfs_tool.py` with correct syntax.**

---

### Step 3: Start Leader (VM1)

**SSH into VM1:**
```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
```

**On VM1, run:**
```bash
cd ~/mp4

# Verify port is free
lsof -ti:5000 && echo "Port 5000 still in use!" || echo "Port 5000 is free"

# Start service
nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8901.cs.illinois.edu >hydfs.log 2>&1 &

# Wait 3 seconds
sleep 3

# Verify it's running (should show process)
ps aux | grep hydfs_service | grep -v grep

# Check logs (should NOT show "Address already in use")
tail -10 hydfs.log
```

**Expected output in logs:**
```
Starting HyDFS Node on fa25-cs425-8901.cs.illinois.edu:5000
[HyDFS] Storage directory ready: /home/hlad2/mp4/storage_fa25-cs425-8901.cs.illinois.edu_5000
[HyDFS] Server started on 0.0.0.0:5300
```

**If you see "Address already in use":**
```bash
# Kill everything and retry
pkill -9 -f hydfs_service
lsof -ti:5000 | xargs kill -9
sleep 2
# Retry the nohup command
```

---

### Step 4: Start Workers (VMs 2-10)

**From your LOCAL machine, run these ONE AT A TIME:**

```bash
ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8902.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8903.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8903.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8904.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8904.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8905.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8905.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8906.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8906.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8907.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8907.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8908.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8908.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8909.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8909.cs.illinois.edu >hydfs.log 2>&1 &'

ssh hlad2@fa25-cs425-8910.cs.illinois.edu 'cd ~/mp4 && lsof -ti:5000 | xargs kill -9 2>/dev/null; nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8910.cs.illinois.edu >hydfs.log 2>&1 &'
```

**Wait 20 seconds after the last command.**

---

### Step 5: Verify Cluster

```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu 'cd ~/mp4 && echo "LIST_MEM" | nc localhost 5002'
```

**Should show 10 nodes.**

---

### Step 6: Test Upload (CORRECT SYNTAX)

**On VM1:**
```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv
```

**Note**: Use `--hydfs_mp2_port 5000`, NOT `--ip` or `--introducer`!

---

### Step 7: Test Download (CORRECT SYNTAX)

**On VM2:**
```bash
ssh hlad2@fa25-cs425-8902.cs.illinois.edu
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv downloaded_dataset1.csv
```

**Note**: 
- Use `--hydfs_mp2_port 5000`
- Syntax: `get <hydfs_file> <local_file>`
- So: `get dataset1.csv downloaded_dataset1.csv`

---

## Key Points

1. **ALWAYS clean ports before starting** - This fixes Problems 1 & 2
2. **ALWAYS deploy code first** - This fixes Problem 3
3. **Use correct syntax**: `--hydfs_mp2_port 5000`, not `--ip` or `--introducer`
4. **Check logs if something fails**: `tail -20 ~/mp4/hydfs.log`
5. **Verify processes are running**: `ps aux | grep hydfs_service | grep -v grep`

---

## Quick Verification Commands

```bash
# Check if processes are running on all VMs
for i in 01 02 03 04 05 06 07 08 09 10; do
  echo "VM${i}:"
  ssh hlad2@fa25-cs425-89${i}.cs.illinois.edu 'ps aux | grep hydfs_service | grep -v grep | wc -l'
done

# Check membership
ssh hlad2@fa25-cs425-8901.cs.illinois.edu 'echo "LIST_MEM" | nc localhost 5002 | wc -l'
```

