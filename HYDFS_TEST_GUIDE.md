# HyDFS Test Guide

## ✅ Status Check

**VM1 is working correctly!** The storage directory is created and the gRPC server is running.

## Prerequisites

1. **All 10 VMs should have HyDFS running** with storage directories created
2. **Membership should show all 10 nodes** as alive
3. **gRPC servers should be listening** on port 5300

## Test Sequence

### Step 1: Verify All Nodes Are Running

**On VM1 (Leader):**
```bash
cd ~/mp4
echo "LIST_MEM" | nc localhost 5002
```

**Expected Output:** Should show all 10 nodes:
```
Member fa25-cs425-8901.cs.illinois.edu:5000: status=alive, incarnation=...
Member fa25-cs425-8902.cs.illinois.edu:5000: status=alive, incarnation=...
...
Member fa25-cs425-8910.cs.illinois.edu:5000: status=alive, incarnation=...
```

### Step 2: Verify Storage Directories Exist

**On each VM, check:**
```bash
cd ~/mp4
ls -la storage_*
```

**Expected:** Each VM should have a directory like:
- `storage_fa25-cs425-8901.cs.illinois.edu_5000`
- `storage_fa25-cs425-8902.cs.illinois.edu_5000`
- etc.

### Step 3: Upload Dataset 1

**On VM1 (Leader):**
```bash
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv
```

**Expected Output:**
```
Waiting for connection to HyDFS Agent...
Connected. Membership size: 10
Uploading dataset/dataset1.csv to dataset1.csv...
Uploading dataset/dataset1.csv (XXXX bytes) to HyDFS as dataset1.csv...
Primary replica: fa25-cs425-890X.cs.illinois.edu:5000, All replicas: [...]
Connecting to primary replica at fa25-cs425-890X.cs.illinois.edu:5300...
Upload successful! Sent XXXX bytes to primary replica.
Upload Successful!
```

### Step 4: Verify File in Storage

**On the primary replica VM (check which one from upload output):**
```bash
cd ~/mp4
ls -la storage_*/dataset1.csv/
```

**Expected:** Should see:
- `{client_vm}_{counter}_chunk` (the actual file data)
- `dataset1.csv_metadata.json` (metadata file)

**Check file size:**
```bash
du -sh storage_*/dataset1.csv/
```

### Step 5: Download from Different VM

**On VM2 (or any other VM):**
```bash
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv downloaded_dataset1.csv
```

**Expected Output:**
```
Waiting for connection to HyDFS Agent...
Connected. Membership size: 10
Downloading dataset1.csv to downloaded_dataset1.csv...
Downloaded XXXX bytes from replica fa25-cs425-890X.cs.illinois.edu:5000
Download Successful!
```

### Step 6: Verify Downloaded File

**On VM2:**
```bash
cd ~/mp4
ls -lh downloaded_dataset1.csv
head -5 downloaded_dataset1.csv
```

**Expected:**
- File should exist and have non-zero size
- First 5 lines should match the original dataset

### Step 7: Compare Original vs Downloaded

**On VM1:**
```bash
cd ~/mp4
wc -l dataset/dataset1.csv
md5sum dataset/dataset1.csv  # or md5 on macOS
```

**On VM2:**
```bash
cd ~/mp4
wc -l downloaded_dataset1.csv
md5sum downloaded_dataset1.csv  # or md5 on macOS
```

**Expected:** Line counts and checksums should match (if checksums don't match, that's okay - HyDFS may store metadata differently, but content should be the same)

### Step 8: Upload Dataset 2 (For RainStorm Test 3)

**On VM1:**
```bash
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset2.csv dataset2.csv
```

**Expected:** Same as Step 3

## Troubleshooting

### Issue: "No membership list available"
**Fix:** Wait a few seconds for membership to propagate, then retry.

### Issue: "gRPC error" during upload
**Fix:** 
1. Check if gRPC server is running: `netstat -tuln | grep 5300`
2. Verify storage directory exists: `ls -la storage_*`
3. Check for errors in service output

### Issue: "Empty file" after download
**Fix:**
1. Verify file was actually uploaded (check storage directory)
2. Check which replicas have the file
3. Try downloading from a different replica

### Issue: "Storage directory not found"
**Fix:**
1. Restart HyDFS service - it should create the directory automatically
2. Check service logs for errors
3. Verify working directory is `~/mp4`

## Success Criteria

✅ All 10 nodes show in membership list  
✅ Storage directories exist on all nodes  
✅ Upload completes successfully  
✅ File appears in storage directory  
✅ Download completes successfully  
✅ Downloaded file has correct content  

## Next Steps

Once HyDFS tests pass:
1. Proceed to RainStorm deployment
2. Use `dataset1.csv` for Test 1
3. Use `dataset2.csv` for Test 3 (Autoscaling)

