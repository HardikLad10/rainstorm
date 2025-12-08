# Storage Directory Analysis

## Is the Storage Directory Part of the Design?

**YES - The storage directory is a REQUIRED part of the original MP3 HyDFS design.**

### Evidence from Original MP3 Code:

1. **MP3/nodeHyDFS.py (lines 58-59)**:
   ```python
   self.local_dir = f"storage_{node_id.split('_')[0]}_{node_id.split('_')[1]}"
   os.makedirs(self.local_dir, exist_ok=True)  # local directory for this node
   ```

2. **MP3/DFSHandler.py** uses `self.node.local_dir` extensively:
   - Line 89: `save_dir = os.path.join(self.node.local_dir, fname)`
   - Line 134: `file_path = os.path.join(self.node.local_dir, fname, chunk_name)`
   - Line 160: `meta_save_path = os.path.join(self.node.local_dir, fname, ...)`

### Our Implementation:

**hydfs_server.py (lines 48-50)**:
```python
self.local_dir = f"storage_{self.ip}_{self.port}"
if not os.path.exists(self.local_dir):
    os.makedirs(self.local_dir)
```

## Why the Storage Directory is Critical:

1. **File Storage**: All HyDFS files are stored in subdirectories under `storage_{ip}_{port}/`
2. **Metadata Storage**: Each file's metadata JSON is stored in `storage_{ip}_{port}/{filename}/{filename}_metadata.json`
3. **Chunk Storage**: File chunks are stored as `storage_{ip}_{port}/{filename}/{client_vm}_{counter}_chunk`
4. **Tombstone Markers**: Deleted files are marked with `storage_{ip}_{port}/{filename}/tombstone`

## Why It Might Not Exist:

1. **Service Never Reached `HyDFSAdapter.__init__()`**: If `hydfs_service.py` crashed before calling `run_hydfs_server()`
2. **Silent Failure**: `os.makedirs()` might have failed due to permissions but exception was caught
3. **Different Working Directory**: Service might be running from a different directory than expected
4. **Service Restart**: Directory was deleted or service was restarted before adapter initialization

## Impact on Program:

**CRITICAL BUG**: If the storage directory doesn't exist:
- ✅ **Membership protocol works** (uses UDP, doesn't need storage)
- ❌ **File uploads FAIL** (DFSHandler tries to write to `self.node.local_dir` which doesn't exist)
- ❌ **File downloads FAIL** (DFSHandler tries to read from `self.node.local_dir` which doesn't exist)
- ❌ **HyDFS is non-functional** for file operations

## Solution:

The storage directory MUST be created when `HyDFSAdapter` is instantiated. If it doesn't exist, the service is broken.

**Fix**: Ensure `os.makedirs()` succeeds and add error handling/logging to detect failures.

