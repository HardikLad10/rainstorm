# Manual HyDFS Deployment Steps
## Bulletproof Procedure - No Scripts Required

### Current State Analysis
- **VM1**: Leader running (may have duplicates)
- **VM7**: Stale process running
- **VMs 2-6, 8-10**: No processes

### Step 1: Clean ALL VMs (Run on Local Machine)

Copy and paste these commands one by one:

```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8903.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8904.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8905.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8906.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8907.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8908.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8909.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
ssh hlad2@fa25-cs425-8910.cs.illinois.edu 'pkill -9 -f hydfs_service; pkill -9 -f python3.12.*hydfs; lsof -ti:5000 | xargs kill -9 2>/dev/null; sleep 1'
```

**Wait 3 seconds after all commands complete.**

---

### Step 2: Start Leader (VM1)

**SSH into VM1:**
```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
```

**Once on VM1, run:**
```bash
cd ~/mp4
nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8901.cs.illinois.edu >hydfs.log 2>&1 &
sleep 3
ps aux | grep hydfs_service | grep -v grep
tail -5 hydfs.log
```

**Verify output shows:**
- Process is running
- `[HyDFS] Storage directory ready: ...`
- `[HyDFS] Server started on 0.0.0.0:5300`

**If you see "Address already in use":**
```bash
lsof -ti:5000 | xargs kill -9
sleep 2
# Then retry the nohup command above
```

---

### Step 3: Start Workers (VMs 2-10)

**Run these commands ONE AT A TIME from your LOCAL machine:**

```bash
ssh hlad2@fa25-cs425-8902.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8902.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8903.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8903.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8904.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8904.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8905.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8905.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8906.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8906.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8907.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8907.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8908.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8908.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8909.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8909.cs.illinois.edu >hydfs.log 2>&1 &'
ssh hlad2@fa25-cs425-8910.cs.illinois.edu 'cd ~/mp4 && nohup python3.12 -u hydfs_service.py --port 5000 --introducer fa25-cs425-8901.cs.illinois.edu:5000 --ip fa25-cs425-8910.cs.illinois.edu >hydfs.log 2>&1 &'
```

**Wait 20 seconds after starting the last worker.**

---

### Step 4: Verify Cluster

**On VM1, check membership:**
```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
cd ~/mp4
echo "LIST_MEM" | nc localhost 5002
```

**Expected output:** Should show 10 nodes:
```
Member fa25-cs425-8901.cs.illinois.edu:5000: status=alive, incarnation=...
Member fa25-cs425-8902.cs.illinois.edu:5000: status=alive, incarnation=...
...
Member fa25-cs425-8910.cs.illinois.edu:5000: status=alive, incarnation=...
```

**If you see fewer than 10 nodes:**
- Wait another 10 seconds and check again
- Membership propagation takes time (failure detection is disabled, so nodes won't be marked as failed)

---

### Step 5: Test Upload

**On VM1:**
```bash
ssh hlad2@fa25-cs425-8901.cs.illinois.edu
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv
```

**Expected:** "Upload Successful!"

---

### Step 6: Test Download

**On VM2:**
```bash
ssh hlad2@fa25-cs425-8902.cs.illinois.edu
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv downloaded_dataset1.csv
ls -lh downloaded_dataset1.csv
```

**Expected:** File should exist and have non-zero size.

---

## Troubleshooting

### If membership shows < 10 nodes:
- **Wait longer** - With failure detection disabled, nodes take time to join
- **Check logs on each VM:** `tail -20 ~/mp4/hydfs.log`
- **Verify processes are running:** `ps aux | grep hydfs_service | grep -v grep`

### If upload fails:
- Verify membership has 10 nodes
- Check storage directory exists: `ls -la ~/mp4/storage_*`

### If download fails:
- The chunk parsing fix requires services to be restarted
- Restart all services using Step 1-4 above

---

## Key Points
1. **Failure detection is DISABLED** - Nodes won't be marked as failed, but they also take longer to join
2. **Wait 20 seconds** after starting workers before checking membership
3. **Run commands sequentially** - Don't parallelize the worker startup
4. **Check logs** if something doesn't work: `tail -20 ~/mp4/hydfs.log`

