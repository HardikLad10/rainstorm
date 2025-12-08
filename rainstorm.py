
import sys
import os
import time
import socket
import threading
import json
import subprocess
import random
import argparse
import signal 
from collections import defaultdict
import hydfs_client

# Add MP2 and MP3 to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP2'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))

import membership
import protocol

# Configuration
# LEADER_PORT and WORKER_PORT will be derived from MP2 port

class RainStorm:
    def __init__(self, args):
        self.args = args
        self.is_leader = False
        # Force 127.0.0.1 for localhost simulation
        self.node_id = f"{args.ip}:{args.port}"
        ts = int(time.time())
        self.run_id = ts  # Stable identifier for this RainStorm run
        self.log_file = f"rainstorm_{args.port}_{ts}.log"
        self.membership = None
        self.workers = {} 
        self.tasks = {} # Leader: all tasks. Worker: local tasks.
        self.stages = []
        self.auto_started = False
        
        # RM State
        self.task_metrics = defaultdict(dict) # task_id -> {src_rate, proc_rate, timestamp}
        self.stage_scaling_cooldown = defaultdict(float) # stage_id -> last_scale_time
        
        self.global_port_counter = 40000 # Start task ports at 40000

        self.setup_membership()

        # Determine role
        if args.n_stages:
            self.is_leader = True
            self.run_leader()
        else:
            self.run_worker()

    # [在 RainStorm 类内部添加此方法]
    def monitor_local_tasks(self):
        self.log("Worker Task Monitor started")
        while True:
            time.sleep(1)
            # 复制一份 keys 防止遍历时修改
            current_tasks = list(self.task_processes.keys())
            
            for task_id in current_tasks:
                proc = self.task_processes.get(task_id)
                if proc:
                    # poll() 返回 None 表示进程还在运行，返回数字表示退出码
                    status = proc.poll()
                    if status is not None:
                        self.log(f"Detected local task {task_id} exited with status {status}")
                        # 从本地记录中移除
                        del self.task_processes[task_id]
                        if task_id in self.tasks:
                            del self.tasks[task_id]
                        
                        # 通知 Leader 任务挂了
                        try:
                            # 注意：这里需要构建 Leader 的地址
                            leader_ip = self.args.introducer.split(':')[0] # 假设 Introducer 就是 Leader，或者从 assign args 里保存 Leader 地址
                            # 更保险的做法是在 assign_task 时保存 leader 地址，这里我们先尝试从 args 或现存信息获取
                            # 简单起见，我们遍历 self.tasks 信息或者让 Worker 保存 Leader 地址
                            # 现在的代码在 start_task 里收到了 leader_ip，我们需要保存它
                            pass 
                        except:
                            pass
                        
                        # 发送 TASK_STOPPED 给 Leader (需要先保存 Leader 地址)
                        if hasattr(self, 'current_leader_address'):
                             self.send_control_cmd(self.current_leader_address, protocol.CMD_TASK_STOPPED, {
                                 'task_id': task_id,
                                 'reason': f'Process exited with status {status}'
                             })

    def setup_membership(self):
        # Initialize MP2 Daemon
        # We need to run it in a separate thread
        self.membership = membership.Daemon(
            hostname=self.args.ip, # Use provided IP
            introducer=self.args.introducer,
            port=self.args.port,
            mode='gossip',
            drop=0.0,
            t_fail=999999.0,   # Effectively disable failure detection
            t_cleanup=999999.0,
            t_suspect=999999.0,
            heartbeat_interval=1,
            control_port=self.args.port + 2
        )
        
        if self.membership.id != self.membership.introducer:
             threading.Thread(target=self.membership.join_loop, daemon=True).start()

        threading.Thread(target=self.membership.receiver, daemon=True).start()
        threading.Thread(target=self.membership.gossip, daemon=True).start()
        # DISABLED: threading.Thread(target=self.membership.failure_checker, daemon=True).start()
        # We can also use membership list to track workers

    def log(self, message):
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        with open(self.log_file, "a") as f:
            f.write(f"[{ts}] {message}\n")
        print(message, flush=True)



    def run_leader(self):
        # [新增] 初始化 HyDFS Client，用于创建输出文件
        self.dfs_client = hydfs_client.HyDFSClient("leader", self.args.hydfs_mp2_port)
        
        self.log(f"Starting RainStorm Leader on {self.node_id}")
        self.log(f"RUN START: stages={self.args.n_stages}, tasks_per_stage={self.args.n_tasks}, src={self.args.hydfs_src}, dest={self.args.hydfs_dest}")
        
        # Start Leader Control Server
        self.control_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.control_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.control_sock.bind(('0.0.0.0', self.args.port + 1))
            self.control_sock.listen(5)
            threading.Thread(target=self.leader_control_server, daemon=True).start()
        except OSError as e:
            self.log(f"ERROR: Failed to bind control port {self.args.port + 1}: {e}")
            self.log("  -> Port may be in use. Kill existing processes: pkill -f rainstorm.py")
            raise
        
        # Parse topology
        self.parse_topology()
        
        # Wait for workers to join (via membership)
        self.log("Waiting for workers...")
        self.log("  -> Start workers on VMs 2-10, then type 'start' in this console")
        time.sleep(5) # Give some time for gossip
        
        # Don't schedule tasks yet - wait for 'start' command
        # Tasks will be scheduled when user types 'start' in leader_loop
        
        # Start Resource Manager
        if self.args.autoscale:
            threading.Thread(target=self.resource_manager, daemon=True).start()
            
        # Start Failure Monitor
        threading.Thread(target=self.monitor_failures, daemon=True).start()
        
        # Command loop
        try:
            self.leader_loop()
        finally:
            self.log("RUN END: Leader shutting down")

    def maybe_auto_start(self):
        """
        Automatically schedule tasks when running without an interactive TTY
        or when --auto_start is provided. This is used by our local simulation
        scripts to bring up the cluster headlessly.
        """
        if self.auto_started:
            return

        # Try to schedule; schedule_tasks will no-op if already scheduled
        self.schedule_tasks(auto_start=True)

        source_info = self.tasks.get("source_task", {})
        if source_info.get("worker"):
            self.auto_started = True
            self.log("Auto-start: tasks scheduled and running.")

    def monitor_failures(self):
        self.log("Failure Monitor started")
        while True:
            time.sleep(1)
            
            failed_tasks = []
            
            # Snapshot of current tasks
            current_tasks = list(self.tasks.items())
            
            for tid, info in current_tasks:
                worker_node = info.get('worker')
                
                # Only check tasks that have been assigned to workers
                # Tasks with worker=None haven't been scheduled yet
                if worker_node is None:
                    continue
                
                is_alive = False
                if self.membership:
                    member = self.membership.members.get(worker_node)
                    if member and member.status == 'alive':
                        is_alive = True
                
                if not is_alive:
                    self.log(f"Detected failure of worker {worker_node} for task {tid}")
                    failed_tasks.append(tid)
            
            if failed_tasks:
                self.reschedule_tasks(failed_tasks)

    def reschedule_tasks(self, failed_task_ids):
        # Get alive workers
        alive_members = [m.id for m in self.membership.members.values() if m.status == 'alive' and m.id != self.node_id]
        
        if not alive_members:
            # print("No alive workers available for rescheduling!")
            return

        for task_id in failed_task_ids:
            # Pick a new worker
            new_worker = random.choice(alive_members)
            
            if not hasattr(self, 'global_port_counter'):
                self.global_port_counter = 40000
            
            new_port = self.global_port_counter
            self.global_port_counter += 1
            
            self.log(f"Task Failure Restart: Rescheduling {task_id} to {new_worker}:{new_port}")
            
            # Update task info
            self.tasks[task_id]['worker'] = new_worker
            self.tasks[task_id]['port'] = new_port
            self.tasks[task_id]['is_restart'] = True  # Flag for restart logging
            # Reset PID?
            if 'pid' in self.tasks[task_id]:
                del self.tasks[task_id]['pid']
                
            # Send ASSIGN_TASK (will be flagged as restart)
            self.send_assign_task(new_worker, task_id, is_restart=True)
            
            # We need to update topology for everyone connected to this task
            stage_id = self.tasks[task_id]['stage']
            
            # Trigger updates
            self.broadcast_topology_update(stage_id)


    def parse_topology(self):
        # <Nstages> <Ntasks_per_stage> <op1_exe> <op1_args> ...
        n_stages = int(self.args.n_stages)
        tasks_per_stage = int(self.args.n_tasks)
        
        ops = []
        
        current_arg_idx = 0
        for i in range(n_stages):
            op_exe = self.args.ops[current_arg_idx]
            op_args = self.args.ops[current_arg_idx+1]
            ops.append((op_exe, op_args))
            current_arg_idx += 2
            
        self.stages = []
        for i in range(n_stages):
            stage = {
                'id': i,
                'op_exe': ops[i][0],
                'op_args': ops[i][1],
                'tasks': []
            }
            for j in range(tasks_per_stage):
                task_id = f"stage{i}_task{j}"
                stage['tasks'].append(task_id)
                self.tasks[task_id] = {
                    'id': task_id,
                    'stage': i,
                    'worker': None,
                    'port': 0 # Will be assigned during scheduling
                }
            self.stages.append(stage)
            

    def schedule_tasks(self, auto_start=False):
        # [新增逻辑开始] >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
        # 在任务开始前，Leader 负责在 HyDFS 创建全局输出文件
        # 避免 Task 启动时因为文件不存在而 Append 失败
        if self.args.hydfs_dest:
            self.log(f"Ensuring output file {self.args.hydfs_dest} exists in HyDFS...")
            
            # 1. 创建一个本地空文件作为模板
            dummy_file = f"empty_{int(time.time())}.tmp"
            with open(dummy_file, 'w') as f:
                pass
            
            # 2. 调用 HyDFS Create 将其上传
            # 注意：即使文件已存在，覆盖它通常也是安全的（对应新的 Run）
            if self.dfs_client.create(dummy_file, self.args.hydfs_dest):
                self.log(f"Created HyDFS output file: {self.args.hydfs_dest}")
            else:
                self.log(f"WARNING: Failed to create HyDFS output file: {self.args.hydfs_dest}")
            
            # 3. 清理本地临时文件
            if os.path.exists(dummy_file):
                os.remove(dummy_file)
        # [新增逻辑结束] <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<

        # Check if tasks have already been scheduled
        if 'source_task' in self.tasks and self.tasks['source_task'].get('worker'):
             self.log("Tasks already scheduled.")
             return

        # Get alive members
        # Exclude self (Leader) from workers
        alive_members = [m.id for m in self.membership.members.values() if m.status == 'alive' and m.id != self.node_id]

        if not alive_members:
            if auto_start:
                 self.log(f"No alive workers found during auto-start. Use 'start' command when workers join.")
            else:
                 self.log("No alive workers found! Cannot start.")
            return

        self.log(f"Scheduling tasks to {len(alive_members)} workers: {alive_members}")
        
        worker_idx = 0
        if not hasattr(self, 'global_port_counter'):
            self.global_port_counter = 40000 # Start task ports at 40000
        
        # Schedule Source Task (Stage -1)
        source_task_id = "source_task"
        source_worker = alive_members[worker_idx % len(alive_members)]
        worker_idx += 1
        
        self.tasks[source_task_id] = {
            'id': source_task_id,
            'stage': -1,
            'worker': source_worker,
            'port': self.global_port_counter
        }
        self.global_port_counter += 1
        self.send_assign_task(source_worker, source_task_id)
        
        # Schedule Regular Stages
        for stage in self.stages:
            for task_id in stage['tasks']:
                worker_node = alive_members[worker_idx % len(alive_members)]
                worker_idx += 1
                
                self.tasks[task_id]['worker'] = worker_node
                self.tasks[task_id]['port'] = self.global_port_counter
                self.global_port_counter += 1
                
                self.send_assign_task(worker_node, task_id)
        
        # Connect Stages
        self.connect_stages()

    def connect_stages(self):
        # Connect Source -> Stage 0
        source_task_id = "source_task"
        stage0_tasks = self.stages[0]['tasks']
        
        # We need to know task IDs for downstream.
        # Downstream receives {task_id: {ip, port}}
        self.send_update_downstream(source_task_id, stage0_tasks)
        for task_id in stage0_tasks:
            self.send_update_upstream(task_id, [source_task_id])
        
        # Connect Stage i -> Stage i+1
        for i in range(len(self.stages) - 1):
            current_stage_tasks = self.stages[i]['tasks']
            next_stage_tasks = self.stages[i+1]['tasks']
            
            for task_id in current_stage_tasks:
                self.send_update_downstream(task_id, next_stage_tasks)
            
            for task_id in next_stage_tasks:
                self.send_update_upstream(task_id, current_stage_tasks)

    def send_update_downstream(self, task_id, downstream_task_ids):
        task_info = self.tasks[task_id]
        worker_node = task_info['worker']
        
        downstream_info = {}
        for dt_id in downstream_task_ids:
            dt_info = self.tasks[dt_id]
            dt_ip = dt_info['worker'].split(':')[0]
            downstream_info[dt_id] = {'ip': dt_ip, 'port': dt_info['port']}
            
        self.send_control_cmd(worker_node, protocol.CMD_UPDATE_DOWNSTREAM, {'task_id': task_id, 'downstream': downstream_info})

    def send_update_upstream(self, task_id, upstream_task_ids):
        task_info = self.tasks[task_id]
        worker_node = task_info['worker']
        
        upstream_info = {}
        for ut_id in upstream_task_ids:
            ut_info = self.tasks[ut_id]
            ut_ip = ut_info['worker'].split(':')[0]
            upstream_info[ut_id] = {'ip': ut_ip, 'port': ut_info['port']}
            
        self.send_control_cmd(worker_node, protocol.CMD_UPDATE_UPSTREAM, {'task_id': task_id, 'upstream': upstream_info})

    def send_control_cmd(self, worker_node, cmd, args):
        try:
            ip, port_str = worker_node.split(':')
            # worker_port = int(port_str) + 1 # Control port is MP2 port + 1
            # Actually, Worker Control Port is MP2 port + 1
            worker_port = int(port_str) + 1
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((ip, worker_port))
            protocol.send_msg(sock, protocol.MSG_TYPE_CONTROL, {'cmd': cmd, 'args': args})
            sock.close()
        except Exception as e:
            # print(f"Failed to send {cmd} to {worker_node}: {e}")
            pass

    def send_assign_task(self, worker_node, task_id, is_restart=False):
        task_info = self.tasks[task_id]
        stage_id = task_info['stage']
        
        if stage_id == -1:
            # Source Task
            op_exe = "None"
            op_args = "None"
        else:
            stage = self.stages[stage_id]
            op_exe = stage['op_exe']
            op_args = stage['op_args']
        has_downstream = True
        if stage_id >= 0 and stage_id == len(self.stages) - 1:
            has_downstream = False
        
        payload = {
            'task_id': task_id,
            'stage_id': stage_id,
            'op_exe': op_exe,
            'op_args': op_args,
            'port': task_info['port'],
            'leader_ip': self.node_id.split(':')[0],
            'leader_port': self.args.port + 1, # Leader control port
            'hydfs_src': self.args.hydfs_src,
            'hydfs_dest': self.args.hydfs_dest,
            'exactly_once': self.args.exactly_once,
            'input_rate': self.args.input_rate,
            'hydfs_mp2_port': self.args.hydfs_mp2_port, # Pass HyDFS MP2 port to Worker/Task
            'is_restart': is_restart,  # Flag for restart logging
            'run_id': getattr(self, "run_id", None),
            'has_downstream': has_downstream
        }
        
        self.send_control_cmd(worker_node, protocol.CMD_ASSIGN_TASK, payload)
        self.log(f"Assigned {task_id} to {worker_node} with port {task_info['port']}")

    def leader_control_server(self):
        while True:
            try:
                conn, addr = self.control_sock.accept()
                threading.Thread(target=self.handle_leader_control, args=(conn,), daemon=True).start()
            except:
                break

    def handle_leader_control(self, conn):
        try:
            msg_type, payload = protocol.recv_msg(conn)
            if msg_type == protocol.MSG_TYPE_CONTROL:
                cmd = payload['cmd']
                args = payload['args']
                
                if cmd == protocol.CMD_REPORT_METRIC:
                    task_id = args['task_id']
                    self.task_metrics[task_id] = {
                        'read_rate': args.get('read_rate', 0),
                        'proc_rate': args.get('proc_rate', 0),
                        'timestamp': time.time()
                    }
                    # 降低日志频率（可选）：只有当速率变化大时才打印，或者每N次打印一次，防止刷屏
                    self.log(f"Metric {task_id}: read={args.get('read_rate',0):.2f}, proc={args.get('proc_rate',0):.2f}")

                elif cmd == protocol.CMD_TASK_STARTED:
                    task_id = args['task_id']
                    pid = args['pid']
                    log_file = args.get('log_file', '')
                    is_restart = args.get('is_restart', False)
                    if task_id in self.tasks:
                        self.tasks[task_id]['pid'] = pid
                        if log_file:
                            self.tasks[task_id]['log_file'] = log_file
                        
                        # 获取任务的操作类型名称用于日志
                        stage_id = self.tasks[task_id]['stage']
                        if stage_id == -1:
                            op_exe = "Source"
                        else:
                            stage = self.stages[stage_id]
                            op_exe = stage['op_exe']
                        
                        if is_restart:
                            self.log(f"Task Restarted: VM={self.tasks[task_id]['worker']}, PID={pid}, Op={op_exe}, Log={log_file}")
                        else:
                            self.log(f"Task Started: VM={self.tasks[task_id]['worker']}, PID={pid}, Op={op_exe}, Log={log_file}")
                
                elif cmd == protocol.CMD_TASK_STOPPED:
                    task_id = args['task_id']
                    reason = args.get('reason', 'unknown')
                    
                    # 关键逻辑修改：
                    # 只要任务还在 self.tasks 列表中，说明它不应该停止。
                    # 无论是 crash 还是 kill_task，都应该重启。
                    # 如果是 Scale Down，任务早已被从 self.tasks 移除，不会进入此分支。
                    if task_id in self.tasks:
                        self.log(f"Task Stopped (Failure Detected): {task_id}, Reason={reason}")
                        self.log(f"Triggering immediate reschedule for {task_id}...")
                        
                        # 启动新线程进行重新调度，避免阻塞控制循环
                        threading.Thread(target=self.reschedule_tasks, args=([task_id],)).start()

        except Exception as e:
            print(f"Error in handle_leader_control: {e}")
        finally:
            conn.close()

    def leader_loop(self):
        # Always require explicit 'start' command for leader
        # Only auto-start if --auto_start flag is explicitly passed
        if getattr(self.args, "auto_start", False):
            if not sys.stdin.isatty():
                # Non-interactive mode with auto_start flag
                print("Leader running in non-interactive mode with auto_start", flush=True)
                while True:
                    self.maybe_auto_start()
                    time.sleep(1)
            else:
                self.log("Auto-start enabled in interactive mode")
                self.maybe_auto_start()

        while True:
            try:
                cmd = input("Leader> ")
                if cmd == "list_tasks":
                    if not self.tasks:
                        print("No tasks scheduled yet. Type 'start' to schedule tasks.")
                    else:
                        print("\n=== Task List ===")
                        for tid, info in self.tasks.items():
                            stage_idx = info['stage']
                            op_exe = "Source"
                            if stage_idx != -1:
                                op_exe = self.stages[stage_idx]['op_exe']
                            
                            worker = info.get('worker', 'Not assigned')
                            port = info.get('port', 'N/A')
                            pid = info.get('pid', 'Not started')
                            log_file = info.get('log_file', 'Unknown')
                            print(f"{tid}:")
                            print(f"  VM={worker}, Port={port}, PID={pid}, Op={op_exe}, Log={log_file}")
                        print("==================\n")

                elif cmd == "list_workers":
                    if not self.membership:
                        print("Membership not initialized")
                    else:
                        print("\n=== Worker List ===")
                        workers = [m.id for m in self.membership.members.values() if m.status == 'alive' and m.id != self.node_id]
                        print(f"Total workers: {len(workers)}")
                        for i, worker in enumerate(workers, 1):
                            print(f"  {i}. {worker}")
                        print("==================\n")

                elif cmd == "start":
                    self.schedule_tasks()
                elif cmd.startswith("kill_task"):
                    parts = cmd.split()
                    if len(parts) == 3:
                        # Format: kill_task <VM> <PID>
                        vm = parts[1]
                        pid = int(parts[2])
                        # Find task by VM and PID
                        found = False
                        for tid, info in self.tasks.items():
                            if info.get('worker') == vm and info.get('pid') == pid:
                                self.log(f"Manual kill requested for {tid} (VM={vm}, PID={pid})")
                                self.send_control_cmd(info['worker'], protocol.CMD_KILL_TASK, {'task_id': tid})
                                found = True
                                break
                        if not found:
                            print(f"No task found with VM={vm} and PID={pid}")
                    else:
                        print("Usage: kill_task <VM> <PID>")
            except EOFError:
                break

    def resource_manager(self):
        self.log("Resource Manager started")
        while True:
            time.sleep(1)
            # Monitor rates and scale
            
            stage_rates = defaultdict(list)
            for tid, metric in self.task_metrics.items():
                if tid in self.tasks:
                    stage_id = self.tasks[tid]['stage']
                    stage_rates[stage_id].append(metric['proc_rate'])
            
            for stage in self.stages:
                sid = stage['id']
                if sid == -1: continue # Don't autoscale source
                
                rates = stage_rates[sid]
                if not rates: continue
                
                avg_rate = sum(rates) / len(rates)
                
                if time.time() - self.stage_scaling_cooldown[sid] < 5:
                    continue
                    
                if avg_rate > self.args.hw:
                    self.log(f"Stage {sid} Load {avg_rate:.2f} > HW {self.args.hw}. Scaling Up.")
                    self.scale_up(sid)
                    self.stage_scaling_cooldown[sid] = time.time()
                elif avg_rate < self.args.lw and len(stage['tasks']) > 1:
                    self.log(f"Stage {sid} Load {avg_rate:.2f} < LW {self.args.lw}. Scaling Down.")
                    self.scale_down(sid)
                    self.stage_scaling_cooldown[sid] = time.time()

    def scale_up(self, stage_id):
        # Add a new task to stage
        stage = self.stages[stage_id]
        task_uid = int(time.time() * 1000)
        new_task_id = f"stage{stage_id}_task{task_uid}"
        
        stage['tasks'].append(new_task_id)
        
        # Find worker
        alive_members = [m.id for m in self.membership.members.values() if m.status == 'alive' and m.id != self.node_id]
        if not alive_members: return
        worker = random.choice(alive_members)
        
        if not hasattr(self, 'global_port_counter'):
            self.global_port_counter = 30000
        
        port = self.global_port_counter
        self.global_port_counter += 1
        
        self.tasks[new_task_id] = {
            'id': new_task_id,
            'stage': stage_id,
            'worker': worker,
            'port': port
        }
        
        # Start the task
        self.send_assign_task(worker, new_task_id)
        
        # Broadcast Updates
        self.broadcast_topology_update(stage_id)

    def scale_down(self, stage_id):
        stage = self.stages[stage_id]
        if len(stage['tasks']) <= 1: return
        
        # Remove last task
        task_to_remove = stage['tasks'].pop()
        task_info = self.tasks[task_to_remove]
        
        # Kill Command
        self.send_control_cmd(task_info['worker'], protocol.CMD_KILL_TASK, {'task_id': task_to_remove})
        
        del self.tasks[task_to_remove]
        
        # Broadcast Updates
        self.broadcast_topology_update(stage_id)

    def broadcast_topology_update(self, changed_stage_id):
        # 1. Update Predecessor (S-1) -> [S]
        if changed_stage_id == 0:
            prev_tasks = ["source_task"]
        else:
            prev_tasks = self.stages[changed_stage_id - 1]['tasks']
            
        current_stage_tasks = self.stages[changed_stage_id]['tasks']
        
        for tid in prev_tasks:
            self.send_update_downstream(tid, current_stage_tasks)
            
        # 2. Update Successor (S+1) -> Needs to know [S] (Upstream)
        if changed_stage_id < len(self.stages) - 1:
            next_stage_tasks = self.stages[changed_stage_id + 1]['tasks']
            for tid in next_stage_tasks:
                self.send_update_upstream(tid, current_stage_tasks)

    def run_worker(self):
        self.log(f"Starting RainStorm Worker on {self.node_id}")
        
        self.task_processes = {}
        
        # Start Control Server
        self.control_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.control_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.control_sock.bind(('0.0.0.0', self.args.port + 1))
        self.control_sock.listen(5)
        
        threading.Thread(target=self.monitor_local_tasks, daemon=True).start()

        try:
             threading.Thread(target=self.membership_updater, daemon=True).start()
             while True:
                conn, addr = self.control_sock.accept()
                threading.Thread(target=self.handle_control, args=(conn,), daemon=True).start()
        except KeyboardInterrupt:
             pass
        finally:
             self.log("Worker shutting down, killing tasks...")
             for tid, proc in self.task_processes.items():
                 try:
                     os.kill(proc.pid, signal.SIGKILL)
                 except:
                     pass

    def membership_updater(self):
        # Now logic might be different if we are decoupled?
        # Worker still needs to send membership to tasks so they know ALIVE members (if checks needed)
        pass

    def handle_control(self, conn):
        msg_type, payload = protocol.recv_msg(conn)
        if msg_type == protocol.MSG_TYPE_CONTROL:
            cmd = payload['cmd']
            args = payload['args']
            
            if cmd == protocol.CMD_ASSIGN_TASK:
                self.start_task(args)
            elif cmd == protocol.CMD_KILL_TASK:
                self.kill_task(args)
            elif cmd == protocol.CMD_UPDATE_DOWNSTREAM:
                self.update_task_downstream(args)
            elif cmd == protocol.CMD_UPDATE_UPSTREAM:
                self.update_task_upstream(args)
        conn.close()

    def update_task_downstream(self, args):
        task_id = args.get('task_id')
        if not task_id:
            return
            
        if task_id not in self.tasks:
            return
            
        port = self.tasks[task_id]['port']
        
        for _ in range(10): # Try for 5 seconds
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.connect(('127.0.0.1', port))
                protocol.send_msg(sock, protocol.MSG_TYPE_CONTROL, {'cmd': protocol.CMD_UPDATE_DOWNSTREAM, 'args': args})
                sock.close()
                return
            except Exception as e:
                time.sleep(0.5)
        
        print(f"Failed to forward UPDATE_DOWNSTREAM to {task_id} after retries")

    def update_task_upstream(self, args):
        task_id = args.get('task_id')
        if not task_id:
            return
            
        if task_id not in self.tasks:
            return
            
        port = self.tasks[task_id]['port']
        
        for _ in range(10):
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.connect(('127.0.0.1', port))
                protocol.send_msg(sock, protocol.MSG_TYPE_CONTROL, {'cmd': protocol.CMD_UPDATE_UPSTREAM, 'args': args})
                sock.close()
                return
            except Exception as e:
                time.sleep(0.5)
        
        print(f"Failed to forward UPDATE_UPSTREAM to {task_id} after retries")

    def start_task(self, args):
        is_restart = args.get('is_restart', False)
        print(f"{'Restarting' if is_restart else 'Starting'} task {args['task_id']}")
        
        # [新增] 保存 Leader 地址供 monitor 使用
        self.current_leader_address = f"{args['leader_ip']}:{args['leader_port']-1}"

        # Track the task
        self.tasks[args['task_id']] = args
        
        # Launch task_manager.py as a subprocess
        log_file = f"task_{args['task_id']}_{int(time.time())}.log"
        self.tasks[args['task_id']]['log_file'] = log_file
        
        # Append hydfs_mp2_port to command
        # task_manager.py args: id stage op_exe op_args port leader_ip leader_port hydfs_src hydfs_dest exactly_once input_rate log_file HYDFS_MP2_PORT is_restart
        
        cmd = [
            sys.executable, "task_manager.py",
            args['task_id'], str(args['stage_id']), args['op_exe'], args['op_args'],
            str(args['port']), args['leader_ip'], str(args['leader_port']),
            args['hydfs_src'], args['hydfs_dest'], str(args['exactly_once']),
            str(args.get('input_rate', 0)),
            log_file,
            str(args.get('hydfs_mp2_port', 5000)), # Default 5000 if not passed
            str(is_restart),  # Pass restart flag
            str(args.get('run_id', '')),  # Run identifier for WAL isolation
            str(args.get('has_downstream', True))
        ]
        proc = subprocess.Popen(cmd)
        self.task_processes[args['task_id']] = proc
        
        # Report PID to Leader
        try:
            self.send_control_cmd(f"{args['leader_ip']}:{args['leader_port']-1}", protocol.CMD_TASK_STARTED, {
                'task_id': args['task_id'],
                'pid': proc.pid,
                'log_file': self.tasks[args['task_id']].get('log_file', '') if isinstance(self.tasks.get(args['task_id']), dict) else '',
                'is_restart': is_restart
            })
        except:
            print(f"Failed to report info to leader for {args['task_id']}")

    def kill_task(self, args):
        task_id = args['task_id']
        print(f"Killing task {task_id}")
        if task_id in self.task_processes:
            proc = self.task_processes[task_id]
            try:
                os.kill(proc.pid, signal.SIGKILL)
            except Exception as e:
                print(f"Error killing task {task_id}: {e}")
        
        if task_id in self.tasks:
            del self.tasks[task_id]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True, help="MP2 Port")
    parser.add_argument("--introducer", type=str, required=True, help="MP2 Introducer")
    parser.add_argument("--ip", type=str, required=True, help="This Machine's IP")
    # Add HyDFS specific arg
    parser.add_argument("--hydfs_mp2_port", type=int, default=5000, help="HyDFS MP2 Port (to find HyDFS nodes)")
    parser.add_argument("--auto_start", action="store_true", help="Automatically start tasks (useful for non-interactive runs)")
    
    args, remaining = parser.parse_known_args()
    
    if len(remaining) > 0:
        # Leader Mode
        if remaining[0] == '--':
            remaining = remaining[1:]
            
        try:
            args.n_stages = int(remaining[0])
            args.n_tasks = int(remaining[1])
            
            ops_end_idx = 2 + (args.n_stages * 2)
            args.ops = remaining[2:ops_end_idx]
            
            args.hydfs_src = remaining[ops_end_idx]
            args.hydfs_dest = remaining[ops_end_idx+1]
            args.exactly_once = remaining[ops_end_idx+2].lower() == 'true'
            args.autoscale = remaining[ops_end_idx+3].lower() == 'true'
            
            if args.autoscale:
                args.input_rate = int(remaining[ops_end_idx+4])
                args.lw = int(remaining[ops_end_idx+5])
                args.hw = int(remaining[ops_end_idx+6])
            else:
                if len(remaining) > ops_end_idx + 4:
                     args.input_rate = int(remaining[ops_end_idx+4])
                else:
                     args.input_rate = 0 

                if len(remaining) > ops_end_idx + 6:
                    args.lw = int(remaining[ops_end_idx+5])
                    args.hw = int(remaining[ops_end_idx+6])
                else:
                    args.lw = 0
                    args.hw = 0
                
        except IndexError:
            print("Invalid RainStorm arguments")
            sys.exit(1)
    else:
        # Worker Mode
        args.n_stages = None

    rs = RainStorm(args)
