# Failure Detection and Restart: Simple Explanation

This document explains how your RainStorm system detects task failures and automatically restarts them.

---

## The Big Picture

**Simple Answer:** "When you kill a task, the Worker VM detects it immediately and tells the Leader. The Leader then picks a new worker and restarts the task automatically."

---

## Two Ways Failures Are Detected

### Method 1: Worker Detects Task Process Died (Primary Method)

**Location:** `rainstorm.py` line 56-91

**What happens:**
- Each Worker VM runs a **monitor thread** that checks its local tasks every second
- It uses `proc.poll()` to check if the task process is still running
- If `poll()` returns a number (not None), the process has exited → **failure detected!**

**Code:**
```python
def monitor_local_tasks(self):
    while True:
        time.sleep(1)
        for task_id in current_tasks:
            proc = self.task_processes.get(task_id)
            status = proc.poll()  # Check if process is alive
            if status is not None:  # Process exited!
                # Task died - notify Leader
                self.send_control_cmd(leader, CMD_TASK_STOPPED, {
                    'task_id': task_id,
                    'reason': f'Process exited with status {status}'
                })
```

**How to explain:** "Each Worker has a monitor thread that checks every second if its task processes are still running. If a process exits (crashes or is killed), it immediately detects it and sends a message to the Leader."

---

### Method 2: Leader Checks Worker Membership (Backup Method)

**Location:** `rainstorm.py` line 185-214

**What happens:**
- Leader runs a **failure monitor thread** that checks every second
- It looks at the membership list to see if workers are still "alive"
- If a worker is marked as "dead" in membership, all its tasks are considered failed

**Code:**
```python
def monitor_failures(self):
    while True:
        time.sleep(1)
        for task_id, info in current_tasks:
            worker_node = info.get('worker')
            # Check if worker is alive in membership
            member = self.membership.members.get(worker_node)
            if member and member.status != 'alive':
                # Worker is dead - reschedule task
                failed_tasks.append(task_id)
        
        if failed_tasks:
            self.reschedule_tasks(failed_tasks)
```

**How to explain:** "The Leader also has a backup monitor that checks if workers are still alive in the membership system. If a whole VM crashes, this catches it."

---

## Complete Flow: What Happens When You Kill a Task

### Step 1: You Kill the Task

```bash
ssh VM3 "kill -9 12346"
```

**What happens:**
- The task process (PID 12346) is forcefully terminated
- The process exits immediately

---

### Step 2: Worker Detects the Failure

**Location:** `rainstorm.py` line 56-91 (`monitor_local_tasks`)

**What happens:**
- Worker's monitor thread checks tasks (runs every 1 second)
- `proc.poll()` returns exit code (not None) → process is dead!
- Worker logs: `"Detected local task stage0_task0 exited with status 9"`

**Code flow:**
```python
# Worker checks every second
status = proc.poll()  # Returns 9 (killed) instead of None (alive)
if status is not None:
    # Task is dead!
```

---

### Step 3: Worker Notifies Leader

**Location:** `rainstorm.py` line 87-91

**What happens:**
- Worker sends `CMD_TASK_STOPPED` message to Leader
- Message contains: `task_id` and `reason`

**Code:**
```python
self.send_control_cmd(leader_address, protocol.CMD_TASK_STOPPED, {
    'task_id': task_id,
    'reason': f'Process exited with status {status}'
})
```

**How to explain:** "The Worker immediately sends a message to the Leader saying 'Hey, task stage0_task0 just died!'"

---

### Step 4: Leader Receives Failure Notification

**Location:** `rainstorm.py` line 509-522

**What happens:**
- Leader receives `CMD_TASK_STOPPED` message
- Checks if task is still in `self.tasks` (if yes, it should be restarted)
- Logs: `"Task Stopped (Failure Detected): stage0_task0, Reason=Process exited with status 9"`
- Logs: `"Triggering immediate reschedule for stage0_task0..."`

**Code:**
```python
elif cmd == protocol.CMD_TASK_STOPPED:
    task_id = args['task_id']
    if task_id in self.tasks:  # Task should still be running
        self.log(f"Task Stopped (Failure Detected): {task_id}")
        # Start reschedule in new thread
        threading.Thread(target=self.reschedule_tasks, args=([task_id],)).start()
```

**How to explain:** "The Leader receives the failure message and immediately starts a reschedule process in a separate thread so it doesn't block."

---

### Step 5: Leader Reschedules the Task

**Location:** `rainstorm.py` line 216-251 (`reschedule_tasks`)

**What happens:**
1. **Pick a new worker** from alive workers
2. **Assign a new port** for the restarted task
3. **Mark as restart** (`is_restart=True`)
4. **Send ASSIGN_TASK** to the new worker
5. **Update topology** so upstream/downstream tasks know about the change

**Code:**
```python
def reschedule_tasks(self, failed_task_ids):
    # Get list of alive workers
    alive_members = [m.id for m in self.membership.members.values() 
                     if m.status == 'alive']
    
    for task_id in failed_task_ids:
        # Pick a random alive worker
        new_worker = random.choice(alive_members)
        
        # Assign new port
        new_port = self.global_port_counter
        self.global_port_counter += 1
        
        # Update task info
        self.tasks[task_id]['worker'] = new_worker
        self.tasks[task_id]['port'] = new_port
        self.tasks[task_id]['is_restart'] = True
        
        # Send ASSIGN_TASK to new worker
        self.send_assign_task(new_worker, task_id, is_restart=True)
        
        # Update topology (tell other tasks about the change)
        self.broadcast_topology_update(stage_id)
```

**How to explain:** "The Leader picks a new worker (could be the same VM or a different one), assigns a new port, and sends an ASSIGN_TASK message. It also updates the topology so other tasks know where to send data now."

---

### Step 6: New Worker Starts the Task

**Location:** `rainstorm.py` line 790-831 (`start_task`)

**What happens:**
- Worker receives `CMD_ASSIGN_TASK` message
- Starts `task_manager.py` as a subprocess
- Passes `is_restart=True` flag
- Task manager loads WAL and restores state

**Code:**
```python
def start_task(self, args):
    is_restart = args.get('is_restart', False)
    
    # Launch task_manager.py
    cmd = [
        sys.executable, "task_manager.py",
        args['task_id'], str(args['stage_id']), 
        # ... other args ...
        str(is_restart),  # Pass restart flag
    ]
    proc = subprocess.Popen(cmd)
    
    # Report to Leader
    self.send_control_cmd(leader, CMD_TASK_STARTED, {
        'task_id': args['task_id'],
        'pid': proc.pid,
        'is_restart': is_restart
    })
```

**How to explain:** "The new worker starts the task as a subprocess. Since `is_restart=True`, the task knows to replay its WAL file to restore what it processed before."

---

### Step 7: Task Replays WAL and Continues

**Location:** `task_manager.py` line 347-390 (`replay_wal`)

**What happens:**
- Task detects `is_restart=True`
- Calls `replay_wal()` to download WAL from HyDFS
- Loads all processed tuple IDs into memory
- Now duplicates are automatically rejected
- Task continues processing from where it left off

**Code:**
```python
if self.is_restart:
    self.replay_wal()  # Restore state

def replay_wal(self):
    # Download WAL from HyDFS
    data = self.dfs_client.get_to_memory(self.hydfs_log_file)
    ids = data.decode('utf-8').split('\n')
    
    # Restore to memory
    for i in ids:
        self.processed_tuples.add(i.strip())
```

**How to explain:** "The restarted task downloads its WAL file from HyDFS, which contains all the tuple IDs it processed before. It loads them into memory, so it knows what it already did. Now when tuples arrive, duplicates are automatically rejected, and it continues processing new tuples."

---

## Visual Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    YOU KILL THE TASK                         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ssh VM3 "kill -9 12346"                                    │
│         │                                                    │
│         ▼                                                    │
│  Task process (PID 12346) exits                             │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│              WORKER DETECTS FAILURE (1 second later)         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  monitor_local_tasks() checks:                               │
│    proc.poll() → Returns 9 (exited!)                        │
│         │                                                    │
│         ▼                                                    │
│  Log: "Detected local task stage0_task0 exited"             │
│         │                                                    │
│         ▼                                                    │
│  Send CMD_TASK_STOPPED to Leader                             │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│              LEADER RECEIVES NOTIFICATION                    │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Leader receives: CMD_TASK_STOPPED                          │
│    task_id: "stage0_task0"                                  │
│    reason: "Process exited with status 9"                   │
│         │                                                    │
│         ▼                                                    │
│  Log: "Task Stopped (Failure Detected): stage0_task0"       │
│         │                                                    │
│         ▼                                                    │
│  Start reschedule_tasks() in new thread                     │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│              LEADER RESCHEDULES TASK                         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  1. Pick new worker (e.g., VM5)                              │
│  2. Assign new port (e.g., 40010)                            │
│  3. Mark is_restart=True                                    │
│  4. Send ASSIGN_TASK to VM5                                  │
│  5. Update topology (tell other tasks)                       │
│         │                                                    │
│         ▼                                                    │
│  Log: "Task Failure Restart: Rescheduling stage0_task0      │
│        to 172.22.95.226:6000:40010"                          │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│              NEW WORKER STARTS TASK                          │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  VM5 receives: ASSIGN_TASK                                   │
│    task_id: "stage0_task0"                                  │
│    is_restart: True                                          │
│         │                                                    │
│         ▼                                                    │
│  Start task_manager.py subprocess                            │
│         │                                                    │
│         ▼                                                    │
│  Task detects is_restart=True                               │
│         │                                                    │
│         ▼                                                    │
│  Call replay_wal()                                          │
│    → Download WAL from HyDFS                                │
│    → Load tuple IDs into processed_tuples set               │
│         │                                                    │
│         ▼                                                    │
│  Report to Leader: CMD_TASK_STARTED                          │
│         │                                                    │
│         ▼                                                    │
│  Log: "Task Restarted: VM=172.22.95.226:6000,               │
│        PID=12350, Op=op_filter.py"                           │
│         │                                                    │
│         ▼                                                    │
│  Task continues processing                                  │
│    → Duplicates automatically rejected                      │
│    → New tuples processed normally                           │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Key Points to Explain to TA

### Q: "How does the system detect failures?"

**Answer:** "We use two methods:
1. **Worker-side detection**: Each Worker has a monitor thread that checks every second if its task processes are still running. If a process exits, it immediately detects it.
2. **Leader-side detection**: The Leader also monitors worker membership. If a whole VM crashes, this catches it.

For Test 2 (killing a single task), the Worker-side detection is what triggers the restart."

**Code to show:** `rainstorm.py` line 56-91 (worker monitor), line 185-214 (leader monitor)

---

### Q: "How does the task get restarted?"

**Answer:** "When the Worker detects a failure, it sends a `CMD_TASK_STOPPED` message to the Leader. The Leader then:
1. Picks a new worker (could be same or different VM)
2. Assigns a new port
3. Sends `ASSIGN_TASK` to the new worker with `is_restart=True`
4. The new worker starts the task, which replays its WAL file to restore state
5. The task continues processing, automatically rejecting duplicates"

**Code to show:** `rainstorm.py` line 509-522 (receive failure), line 216-251 (reschedule)

---

### Q: "How does the restarted task avoid reprocessing?"

**Answer:** "When the task restarts with `is_restart=True`, it calls `replay_wal()`. This function:
1. Downloads the WAL file from HyDFS (or reads local file)
2. Loads all tuple IDs into the `processed_tuples` set
3. Now when tuples arrive, the duplicate check automatically rejects ones that were already processed
4. Only new tuples are processed"

**Code to show:** `task_manager.py` line 347-390 (`replay_wal`), line 638-643 (duplicate check)

---

### Q: "What if the task was in the middle of processing a tuple?"

**Answer:** "Because we use Write-Ahead Logging, we log the tuple ID BEFORE processing. So even if we crash mid-processing:
- The tuple ID is already in the WAL
- On restart, it's loaded into `processed_tuples`
- If the same tuple arrives again, it's rejected as duplicate
- The tuple might be processed twice by the operator, but only one result is output (exactly-once semantics)"

**Code to show:** `task_manager.py` line 651-655 (log before process)

---

## Timing: How Fast Is Detection?

- **Worker detection**: Checks every 1 second → **Maximum 1 second delay**
- **Leader notification**: Immediate (TCP message)
- **Reschedule**: Immediate (starts in new thread)
- **Task restart**: ~2-3 seconds (WAL replay + startup)

**Total time from kill to restart: ~3-5 seconds**

---

## Summary: The Complete Story

1. **You kill task** → Process exits
2. **Worker detects** (within 1 second) → Sends message to Leader
3. **Leader receives** → Starts reschedule
4. **Leader picks new worker** → Sends ASSIGN_TASK
5. **New worker starts task** → Task replays WAL
6. **State restored** → Duplicates auto-rejected
7. **Task continues** → Processing resumes seamlessly

**The Magic:** The system automatically handles everything. You just kill the task, and the system detects, reschedules, and restarts it automatically!

---

**End of Failure Detection Explanation**





