# Bug Tracker - MP4 RainStorm & HyDFS

## Fixed Bugs

### Bug #1: `undefined variable ts` in task_manager.py
- **File**: `task_manager.py`
- **Line**: `log()` function
- **Issue**: Used `ts` instead of `timestamp`
- **Fix**: Changed `ts` → `timestamp`
- **Status**: ✅ Fixed

### Bug #2: `kill_task` command format mismatch
- **File**: `rainstorm.py`
- **Issue**: Expected task_id but requirements specify `<VM> <PID>`
- **Fix**: Modified to accept `kill_task <VM> <PID>` and find corresponding task
- **Status**: ✅ Fixed

### Bug #3: Metrics calculation was average, not instantaneous
- **File**: `task_manager.py`
- **Issue**: Calculated lifetime average instead of instantaneous rate
- **Fix**: Added `last_tuples_processed`, `last_tuples_read`, `last_metric_time` for delta calculation
- **Status**: ✅ Fixed

### Bug #4: Missing "End of Run" and "End of Task" logging
- **File**: `rainstorm.py`, `protocol.py`
- **Issue**: No RUN END or TASK END logging
- **Fix**: Added `RUN START`/`RUN END` logging and `CMD_TASK_STOPPED` protocol command
- **Status**: ✅ Fixed

### Bug #5: `RuntimeError: Task got Future attached to different loop`
- **File**: `hydfs_server.py`
- **Issue**: `asyncio.Event()` and `asyncio.Lock()` created in `__init__` before event loop
- **Fix**: Moved initialization to `run()` method after event loop is set
- **Status**: ✅ Fixed

### Bug #6: `gRPC not found` warning
- **File**: Multiple startup scripts
- **Issue**: Python version mismatch (3.9 vs 3.12)
- **Fix**: Changed all scripts to use `python3.12` explicitly
- **Status**: ✅ Fixed

### Bug #7: Processes die after SSH disconnect
- **File**: Startup scripts
- **Issue**: Buffered output + nohup issues
- **Fix**: Use `python3.12 -u` (unbuffered) and improved nohup invocation
- **Status**: ✅ Fixed

### Bug #8: `OSError: [Errno 98] Address already in use`
- **File**: Multiple
- **Issue**: Zombie processes holding ports
- **Fix**: Added `pkill -9` commands to cleanup scripts
- **Status**: ✅ Fixed

### Bug #9: False node failures (failure detection too aggressive)
- **File**: `membership.py`, `hydfs_service.py`, `rainstorm.py`
- **Issue**: `t_fail=2s` too short, low gossip fanout (2 peers)
- **Fix**: Increased `t_fail=15s`, `t_cleanup=20s`, `t_suspect=10s`, gossip fanout=4
- **User Request**: Disabled failure detection completely for demo
- **Status**: ✅ Fixed (disabled)

### Bug #10: `hydfs_tool.py` can't connect to HyDFS Agent
- **File**: `hydfs_client.py`, `hydfs_tool.py`
- **Issue**: Membership parsing wrong, wait loop too short, no immediate fetch
- **Fix**: Fixed LIST_MEM parsing, increased wait to 10s, added immediate `_fetch_membership_once()`
- **Status**: ✅ Fixed

### Bug #11: `hydfs_tool.py get` argument order reversed
- **File**: `hydfs_tool.py`
- **Issue**: Arguments swapped for `get` action
- **Fix**: Swapped argument order: `get <hydfs_file> <local_file>`
- **Status**: ✅ Fixed

### Bug #12: Empty file downloads (0 bytes)
- **File**: `hydfs_client.py`
- **Issue**: Empty files created even if download fails
- **Fix**: Added error handling to remove empty files on failure
- **Status**: ✅ Fixed

### Bug #13: Chunk filename parsing error (`ValueError: invalid literal for int() with base 10: 'chunk'`)
- **File**: `MP3/DFSHandler.py`
- **Issue**: `list_sorted_chunks` expected format `{something}_{port}_{chunk_number}` but actual is `{client_vm}_{counter}_chunk`
- **Fix**: Updated parsing to handle `{client_vm}_{counter}_chunk` format
- **Status**: ✅ Fixed

### Bug #14: Create file write mode incorrect
- **File**: `MP3/DFSHandler.py`
- **Issue**: Using `"ab"` (append) mode for create operations
- **Fix**: Changed to `"wb"` (write binary) for fresh file creation
- **Status**: ✅ Fixed

### Bug #15: Storage directory not created/verified
- **File**: `hydfs_server.py`
- **Issue**: No error handling or verification for storage directory creation
- **Fix**: Added robust creation, verification, and write permission checks
- **Status**: ✅ Fixed

### Bug #16: `KeyError: 'source_task'` in schedule_tasks
- **File**: `rainstorm.py`
- **Issue**: Checked `self.tasks['source_task']` before it exists
- **Fix**: Changed to check if key exists: `if 'source_task' in self.tasks and self.tasks['source_task'].get('worker')`
- **Status**: ✅ Fixed

### Bug #17: Failure monitor checking unscheduled tasks
- **File**: `rainstorm.py`
- **Issue**: `monitor_failures()` checks tasks with `worker=None` (unscheduled), causing false failures
- **Fix**: Skip tasks with `worker=None` - only check tasks that have been assigned
- **Status**: ✅ Fixed

### Bug #18: Port binding without SO_REUSEADDR
- **File**: `rainstorm.py`
- **Issue**: Leader control socket binds without `SO_REUSEADDR`, causing "Address already in use"
- **Fix**: Added `SO_REUSEADDR` and error handling
- **Status**: ✅ Fixed

### Bug #19: Auto-start scheduling tasks before workers ready
- **File**: `rainstorm.py`
- **Issue**: Leader scheduled tasks immediately even if no workers
- **Fix**: Removed auto-start; tasks only schedule when user types `start`
- **Status**: ✅ Fixed

---

## Known Issues / Design Decisions

### Issue #1: Failure Detection Disabled
- **Reason**: User requested for demo due to time constraints
- **Impact**: Nodes won't be marked as failed automatically
- **Workaround**: Manual monitoring required
- **Status**: ⚠️ By Design (for demo)

### Issue #2: No automatic retry on port conflicts
- **Impact**: Manual cleanup required before starting services
- **Workaround**: Always run cleanup scripts first
- **Status**: ⚠️ By Design (manual control preferred)

---

## Testing Status

- ✅ HyDFS upload working
- ✅ HyDFS download working  
- ✅ Membership protocol stable (10 nodes)
- ✅ Storage directories created correctly
- ✅ Chunk parsing fixed
- ⏳ RainStorm deployment (in progress)
- ⏳ RainStorm task execution (pending)

---

## Deployment Status

- ✅ Code deployed to all 10 VMs
- ✅ All fixes committed and pushed to GitLab
- ✅ Manual deployment guides created
- ✅ Critical fixes documented

