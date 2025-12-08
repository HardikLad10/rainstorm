import sys
import os
import time
import socket
import threading
import json
import traceback
import importlib.util
import queue
import hashlib
from collections import defaultdict

# Add MP2 and MP3 to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP2'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))

import protocol
import hydfs_client

class TaskManager:

    def __init__(self, task_id, stage_id, op_exe, op_args, port, leader_ip, leader_port, hydfs_src, hydfs_dest, exactly_once, input_rate=0, log_file_path=None, hydfs_mp2_port=5000, is_restart=False, run_id=None, has_downstream=True):
        self.task_id = task_id
        self.stage_id = stage_id
        self.op_exe = op_exe
        self.op_args = op_args
        self.port = port
        self.leader_ip = leader_ip
        self.leader_port = leader_port
        self.hydfs_src = hydfs_src
        self.hydfs_dest = hydfs_dest
        self.exactly_once = exactly_once
        self.input_rate = float(input_rate)
        self.is_restart = is_restart
        self.run_id = run_id if run_id is not None else int(time.time())
        self.has_downstream = has_downstream
        
        self.running = True
        self.input_queue = queue.Queue()
        self.output_queues = {} # Map: downstream_task_id -> Queue
        self.downstream_sockets = {} # Map: downstream_task_id -> socket
        self.upstream_sockets = {} # Map: upstream_task_id -> socket
        
        self.processed_tuples = set() # Set of tuple IDs processed
        self.acked_tuples = set() # Set of tuple IDs acked by downstream
        self.upstream_ack_map = {}  # root_id -> upstream sender
        
        # Retransmission Buffer: tuple_id -> (timestamp, tuple_data)
        self.pending_tuples = {} 

        
        # Ensure log directory exists
        log_dir = os.path.dirname(os.path.abspath("."))
        if not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        
        if log_file_path:
            self.log_file = log_file_path
        else:
            self.log_file = f"task_{self.task_id}_{int(time.time())}.log"
        self.hydfs_log_file = f"task_{self.task_id}_{self.run_id}_wal.log"
        self.local_wal_path = f"{self.hydfs_log_file}.local"
        if not self.is_restart and os.path.exists(self.local_wal_path):
            try:
                open(self.local_wal_path, "w").close()
            except Exception:
                pass
        
        # Create log file immediately to ensure it exists
        try:
            self.log_handle = open(self.log_file, 'a', buffering=1)
        except Exception:
            self.log_handle = None  # Will be created on first log
        try:
            self.wal_handle = open(self.local_wal_path, 'a', buffering=1)
        except Exception:
            self.wal_handle = None
        
        self.lock = threading.Lock()
        self.log_lock = threading.Lock()
        self.wal_lock = threading.Lock()
        self.wal_buffer = []
        self.wal_buffer_lock = threading.Lock()
        self.output_buffer = []
        self.output_buffer_lock = threading.Lock()
        
        # Load operator (skip for source tasks)
        if stage_id == -1:
            # Source task doesn't need an operator
            self.operator = None
        else:
            self.operator = self.load_operator(op_exe)
        
        # Metrics
        self.tuples_processed = 0
        self.tuples_read = 0 # For source
        self.start_time = time.time()
        
        # For instantaneous rate calculation
        self.last_tuples_processed = 0
        self.last_tuples_read = 0
        self.last_metric_time = time.time()
        
        # HyDFS Client
        self.dfs_client = hydfs_client.HyDFSClient(self.task_id, hydfs_mp2_port=hydfs_mp2_port)

    def log(self, msg):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        line = f"[{timestamp}] {msg}\n"
        with self.log_lock:
            try:
                if self.log_handle is None or self.log_handle.closed:
                    self.log_handle = open(self.log_file, "a", buffering=1)
                self.log_handle.write(line)
                self.log_handle.flush()
            except Exception:
                # Fallback: try best-effort write
                try:
                    with open(self.log_file, "a") as f:
                        f.write(line)
                except Exception:
                    pass
        # print(f"[{timestamp}] [Task {self.task_id}] {msg}")

    def load_operator(self, op_exe):
        # Assuming op_exe is a python script path
        if not os.path.exists(op_exe):
            self.log(f"Error: Operator file {op_exe} not found")
            return None
            
        spec = importlib.util.spec_from_file_location("operator", op_exe)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def wait_for_downstream(self, timeout=30):
        if not self.has_downstream:
            return True
        waited = 0.0
        while waited < timeout:
            with self.lock:
                if self.downstream_sockets:
                    return True
            time.sleep(0.5)
            waited += 0.5
        self.log(f"WARNING: downstream not connected after {timeout}s; continuing anyway")
        return True

    def append_wal_entry(self, tuple_id):
        try:
            with self.wal_lock:
                if self.wal_handle is None or self.wal_handle.closed:
                    self.wal_handle = open(self.local_wal_path, "a", buffering=1)
                self.wal_handle.write(f"{tuple_id}\n")
                self.wal_handle.flush()
        except Exception as e:
            self.log(f"WAL local write failed for {tuple_id}: {e}")
        with self.wal_buffer_lock:
            self.wal_buffer.append(tuple_id)

    def flush_wal_buffer(self):
        with self.wal_buffer_lock:
            if not self.wal_buffer:
                return
            entries = list(self.wal_buffer)
            self.wal_buffer.clear()
        payload = "".join(f"{tid}\n" for tid in entries).encode("utf-8")
        ok = False
        try:
            ok = self.dfs_client.append(self.hydfs_log_file, content_bytes=payload)
        except Exception as e:
            self.log(f"WAL HyDFS flush failed: {e}")
        if not ok:
            with self.wal_buffer_lock:
                self.wal_buffer = entries + self.wal_buffer

    def wal_flush_loop(self):
        while self.running:
            time.sleep(1)
            self.flush_wal_buffer()

    def buffer_output(self, out_str):
        with self.output_buffer_lock:
            self.output_buffer.append(out_str)

    def flush_output_buffer(self):
        with self.output_buffer_lock:
            if not self.output_buffer:
                return
            entries = list(self.output_buffer)
            self.output_buffer.clear()
        payload = "".join(entries).encode("utf-8")
        ok = False
        try:
            ok = self.dfs_client.append(self.hydfs_dest, content_bytes=payload)
        except Exception as e:
            self.log(f"Output flush failed: {e}")
        if not ok:
            with self.output_buffer_lock:
                self.output_buffer = entries + self.output_buffer

    def output_flush_loop(self):
        while self.running and not self.has_downstream:
            time.sleep(1)
            self.flush_output_buffer()

    def start(self):
        if self.is_restart:
            self.log(f"Restarting task {self.task_id} (Stage {self.stage_id})")
        else:
            self.log(f"Starting task {self.task_id} (Stage {self.stage_id})")
        
        # ------------------------------------------------------------------
        # [STEP 1] 强制等待哈希环稳定 (Hard Stabilization)
        # ------------------------------------------------------------------
        EXPECTED_NODES = 9 # 我们期望看到集群中大部分节点都在
        MAX_WAIT_SEC = 20
        
        self.log(f"Waiting for HyDFS membership to converge (Target: {EXPECTED_NODES} nodes)...")
        start_wait = time.time()
        while True:
            current_count = len(self.dfs_client.membership_list)
            if current_count >= EXPECTED_NODES:
                self.log(f"Membership converged: {current_count} nodes.")
                break
            if time.time() - start_wait > MAX_WAIT_SEC:
                self.log(f"WARNING: Membership timeout. Found {current_count} nodes. Proceeding anyway.")
                break
            time.sleep(1.0)

        # ------------------------------------------------------------------
        # [STEP 2] WAL 文件自愈 (Active Repair)
        # ------------------------------------------------------------------
        if self.exactly_once:
            if not self.is_restart:
                try:
                    seed_path = f"wal_seed_{self.task_id}.tmp"
                    with open(seed_path, "w") as f:
                        f.write("WAL_HEADER_START\n")
                    # Overwrite any stale WAL from previous runs
                    self.dfs_client.create(seed_path, self.hydfs_log_file)
                    os.remove(seed_path)
                    try:
                        with self.wal_lock:
                            if self.wal_handle is None or self.wal_handle.closed:
                                self.wal_handle = open(self.local_wal_path, "a", buffering=1)
                            self.wal_handle.write("WAL_HEADER_START\n")
                            self.wal_handle.flush()
                    except Exception as e:
                        self.log(f"Warning: failed to seed local WAL file: {e}")
                    self.log(f"Seeded fresh WAL file: {self.hydfs_log_file}")
                except Exception as e:
                    self.log(f"Warning: failed to seed WAL file {self.hydfs_log_file}: {e}")

            self.log(f"Initializing WAL file: {self.hydfs_log_file}")
            
            # 这是一个重试循环，直到我们确认可以 Append 为止
            for attempt in range(10):
                # 2.1 验证：尝试 Append 一个无害的换行符
                # 如果这个成功，说明 Primary 节点状态正常，我们可以直接开始工作
                write_success = False
                try:
                    # 尝试追加一个换行符作为“探针”
                    if self.dfs_client.append(self.hydfs_log_file, content_bytes=b"\n"):
                        write_success = True
                except:
                    pass
                
                if write_success:
                    self.log(f"WAL Check Passed (Attempt {attempt+1}).")
                    break # 成功！退出循环
                
                # 2.2 修复：如果 Append 失败，说明 Primary 丢失了文件
                self.log(f"WAL Check Failed (Attempt {attempt+1}). Initiating Repair...")
                
                # A. 尝试从副本捞回旧数据 (保住历史状态)
                existing_data = None
                try:
                    existing_data = self.dfs_client.get_to_memory(self.hydfs_log_file)
                except:
                    pass
                
                # B. 准备用于恢复的数据
                repair_file = f"repair_{self.task_id}.tmp"
                with open(repair_file, 'wb') as f:
                    if existing_data:
                        self.log(f"Recovered {len(existing_data)} bytes from replicas. Restoring to Primary...")
                        f.write(existing_data)
                    else:
                        self.log("No existing data found in replicas. Creating fresh WAL...")
                        f.write(b"WAL_HEADER_START\n")
                
                # C. 强制覆盖上传 (Create)
                # 这会将数据写入当前的 Primary，修复 "FileNotFound" 错误
                self.dfs_client.create(repair_file, self.hydfs_log_file)
                
                if os.path.exists(repair_file):
                    os.remove(repair_file)
                
                # 等待一秒让元数据同步
                time.sleep(2)
            
            # 如果重试 10 次还不行，那就真的没办法了
            if not write_success:
                self.log("CRITICAL: Unable to repair WAL file. Exiting to trigger restart.")
                os._exit(1)

        # ------------------------------------------------------------------
        # [STEP 3] 启动服务
        # ------------------------------------------------------------------
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind(('0.0.0.0', self.port))
        self.server_sock.listen(5)
        
        threading.Thread(target=self.accept_connections, daemon=True).start()
        
        if self.stage_id == -1:
            threading.Thread(target=self.source_loop, daemon=True).start()
        else:
            threading.Thread(target=self.process_loop, daemon=True).start()

        threading.Thread(target=self.metrics_reporter, daemon=True).start()
        if self.exactly_once:
            threading.Thread(target=self.wal_flush_loop, daemon=True).start()
        if not self.has_downstream:
            threading.Thread(target=self.output_flush_loop, daemon=True).start()

        # Notify leader
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((self.leader_ip, self.leader_port))
            protocol.send_msg(sock, protocol.MSG_TYPE_CONTROL, {
                'cmd': protocol.CMD_TASK_STARTED,
                'args': {
                    'task_id': self.task_id,
                    'pid': os.getpid(),
                    'log_file': self.log_file,
                    'is_restart': self.is_restart
                }
            })
            sock.close()
        except Exception as e:
            self.log(f"Failed to notify leader of start: {e}")

        if self.exactly_once:
            if self.is_restart:
                self.replay_wal()
            else:
                self.log("Fresh run detected; skipping WAL replay.")
            threading.Thread(target=self.retransmission_loop, daemon=True).start()

    def replay_wal(self):
        # We need membership first. 
        # But we might not have it yet. 
        # Wait for membership or check local?
        # Actually, initially we might fail.
        # But we can try reading local log file if it exists as cache?
        # For now, just logging attempt.
        self.log("Attempting WAL replay (requires membership update first usually)")
        # In a real system, we'd block until membership is received.
        # But for simplicity, we rely on the fact that if we restarted,
        # the Worker will send us membership shortly.
        # We'll do a lazy replay or just wait a bit.
        time.sleep(2)
        try:
            ids = []
            if os.path.exists(self.local_wal_path):
                with open(self.local_wal_path, "r") as f:
                    ids = f.read().splitlines()
            else:
                data = self.dfs_client.get_to_memory(self.hydfs_log_file)
                if data:
                    ids = data.decode('utf-8').split('\n')

            for i in ids:
                if i.strip():
                    self.processed_tuples.add(i.strip())
            
            # RESTORE TUPLES PROCESSED COUNTER
            # This prevents generating duplicate IDs on restart.
            # Since processed_tuples tracks unique input tuple IDs processed and we generate one output per input (or 0), 
            # using its length as the start for the next counter is a safe approximation to avoid collisions.
            # Ideally we want exact max(counter) but we don't store it.
            # Assuming task_id + counter is unique method.
            self.tuples_processed = len(self.processed_tuples)
            
            self.log(f"Replayed {len(self.processed_tuples)} tuples from WAL. Counter restored to {self.tuples_processed}")
        except Exception as e:
            self.log(f"WAL Replay failed (may be new task): {e}")

    def metrics_reporter(self):
        while self.running:
            time.sleep(1)
            # Calculate instantaneous rates (tuples processed in last second)
            now = time.time()
            elapsed = now - self.last_metric_time
            
            if elapsed > 0:
                # Instantaneous rate = (current - last) / elapsed
                proc_rate = (self.tuples_processed - self.last_tuples_processed) / elapsed
                read_rate = (self.tuples_read - self.last_tuples_read) / elapsed
            else:
                proc_rate = 0
                read_rate = 0
            
            # Update last values for next calculation
            self.last_tuples_processed = self.tuples_processed
            self.last_tuples_read = self.tuples_read
            self.last_metric_time = now
            
            # Send to Leader
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.connect((self.leader_ip, self.leader_port))
                protocol.send_msg(sock, protocol.MSG_TYPE_CONTROL, {
                    'cmd': protocol.CMD_REPORT_METRIC,
                    'args': {
                        'task_id': self.task_id,
                        'proc_rate': proc_rate,  # Instantaneous rate (tuples/sec in last interval)
                        'read_rate': read_rate
                    }
                })
                sock.close()
            except Exception as e:
                # self.log(f"Failed to report metrics: {e}")
                pass

    def accept_connections(self):
        while self.running:
            try:
                conn, addr = self.server_sock.accept()
                threading.Thread(target=self.handle_connection, args=(conn,), daemon=True).start()
            except OSError:
                break

    def handle_connection(self, conn):
        while self.running:
            try:
                msg_type, payload = protocol.recv_msg(conn)
                if not msg_type:
                    break
                
                if msg_type == protocol.MSG_TYPE_DATA:
                    self.input_queue.put(payload)
                elif msg_type == protocol.MSG_TYPE_ACK:
                    self.handle_ack(payload)
                elif msg_type == protocol.MSG_TYPE_CONTROL:
                    self.handle_control(payload)
            except Exception as e:
                self.log(f"Connection error: {e}")
                break
        conn.close()

    def handle_control(self, payload):
        cmd = payload['cmd']
        args = payload['args']
        if cmd == protocol.CMD_UPDATE_DOWNSTREAM:
            self.update_downstream(args)
        elif cmd == protocol.CMD_UPDATE_UPSTREAM:
            self.update_upstream(args)
        elif cmd == protocol.CMD_UPDATE_MEMBERSHIP:
            self.dfs_client.update_membership(args['members'])
            self.log(f"Updated membership: {len(args['members'])} nodes")

    def update_downstream(self, args):
        # args['downstream'] is a dict of task_id -> {ip, port}
        self.log(f"Updating downstream: {args['downstream']}")
        with self.lock:
            # Close existing sockets? Or just update map?
            # For simplicity, just update map and create new sockets on demand or now
            for tid, info in args['downstream'].items():
                if tid in self.downstream_sockets:
                    try:
                        self.downstream_sockets[tid].close()
                    except:
                        pass
                    del self.downstream_sockets[tid]
                
                try:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.connect((info['ip'], info['port']))
                    self.downstream_sockets[tid] = sock
                    self.log(f"Connected to downstream {tid} at {info['ip']}:{info['port']}")
                except Exception as e:
                    self.log(f"Failed to connect to downstream {tid} at {info['ip']}:{info['port']}: {e}")

    def update_upstream(self, args):
        # args['upstream'] is a dict of task_id -> {ip, port}
        self.log(f"Updating upstream: {args['upstream']}")
        with self.lock:
            for tid, info in args['upstream'].items():
                if tid not in self.upstream_sockets:
                    try:
                        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        sock.connect((info['ip'], info['port']))
                        self.upstream_sockets[tid] = sock
                    except Exception as e:
                        self.log(f"Failed to connect to upstream {tid} at {info['ip']}:{info['port']}: {e}")

    def handle_ack(self, payload):
        tuple_id = payload['id']
        upstream_target = None
        with self.lock:
            self.acked_tuples.add(tuple_id)
            if tuple_id in self.pending_tuples:
                del self.pending_tuples[tuple_id]
            upstream_target = self.upstream_ack_map.pop(tuple_id, None)
        if upstream_target and upstream_target in self.upstream_sockets:
            try:
                protocol.send_msg(self.upstream_sockets[upstream_target], protocol.MSG_TYPE_ACK, {'id': tuple_id})
            except Exception as e:
                self.log(f"Failed to forward ACK for {tuple_id} to {upstream_target}: {e}")

    def source_loop(self):
        self.log("Starting source loop")
        
        # Wait for membership (with timeout)
        max_wait = 30
        waited = 0
        while not self.dfs_client.membership_list and waited < max_wait:
            time.sleep(1)
            waited += 1
            if waited % 5 == 0:
                self.log(f"Waiting for HyDFS membership... ({waited}/{max_wait}s)")
        
        if not self.dfs_client.membership_list:
            self.log("ERROR: HyDFS membership not available after 30s. Cannot read from HyDFS.")
            self.log("  -> Check if hydfs_service.py is running on this VM")
            self.log("  -> Trying local file fallback...")
        
        self.log(f"Reading from HyDFS source: {self.hydfs_src}")
        
        file_opened = False
        try:
            # Try HyDFS first
            local_src = f"temp_{self.task_id}_src"
            self.log(f"Attempting to download {self.hydfs_src} from HyDFS to {local_src}...")
            if self.dfs_client.get(self.hydfs_src, local_src):
                if os.path.exists(local_src) and os.path.getsize(local_src) > 0:
                    self.log(f"Successfully downloaded {self.hydfs_src} ({os.path.getsize(local_src)} bytes)")
                    with open(local_src, 'r') as f:
                        self.wait_for_downstream()
                        self.read_file_loop(f)
                        file_opened = True
                else:
                    self.log(f"Downloaded file is empty or missing: {local_src}")
            else:
                self.log("HyDFS Get failed, trying local file directly")
        except Exception as e:
            self.log(f"HyDFS download error: {e}")
            import traceback
            self.log(traceback.format_exc())
        
        # Fallback to local file
        if not file_opened:
            try:
                # Try dataset/ prefix first (most likely location)
                dataset_path = f"dataset/{self.hydfs_src}"
                if os.path.exists(dataset_path):
                    file_size = os.path.getsize(dataset_path)
                    self.log(f"Reading from local dataset file: {dataset_path} ({file_size} bytes)")
                    with open(dataset_path, 'r') as f:
                        self.wait_for_downstream()
                        self.read_file_loop(f)
                        file_opened = True
                # Try as local file path
                elif os.path.exists(self.hydfs_src):
                    file_size = os.path.getsize(self.hydfs_src)
                    self.log(f"Reading from local file: {self.hydfs_src} ({file_size} bytes)")
                    with open(self.hydfs_src, 'r') as f:
                        self.wait_for_downstream()
                        self.read_file_loop(f)
                        file_opened = True
                else:
                    self.log(f"ERROR: Cannot find source file:")
                    self.log(f"  - HyDFS: {self.hydfs_src} (download failed)")
                    self.log(f"  - Local: {self.hydfs_src} (not found)")
                    self.log(f"  - Dataset: {dataset_path} (not found)")
                    self.log("  -> File must be in HyDFS or local filesystem (dataset/ directory)")
            except Exception as e:
                self.log(f"Local file read error: {e}")
                import traceback
                self.log(traceback.format_exc())
        
        if not file_opened:
            self.log("CRITICAL: Failed to open source file from both HyDFS and local filesystem!")
            self.log("  -> Source task will not process any data")
            # [新增] 强制退出，让 Worker 监控线程捕获并重启我们
            os._exit(1)
            
    def read_file_loop(self, f):
        line_num = 0
        while self.running:
            line = f.readline()
            if not line:
                break
            
            line = line.strip()
            tuple_id = f"{self.task_id}_{line_num}"
            tuple_data = {'id': tuple_id, 'root_id': tuple_id, 'key': f"{self.hydfs_src}:{line_num}", 'value': line}
            tuple_data['from_task'] = self.task_id
            tuple_data['origin'] = self.task_id

            # Write-ahead logging for source tuples before emission
            if self.exactly_once:
                with self.lock:
                    if tuple_id not in self.processed_tuples:
                        self.processed_tuples.add(tuple_id)
                        self.append_wal_entry(tuple_id)

            self.send_downstream(tuple_data)
            self.tuples_read += 1
            
            line_num += 1
            
            # Rate Limiting
            if self.input_rate > 0:
                # Target time per tuple
                target_interval = 1.0 / self.input_rate
                time.sleep(target_interval)
            else:
                 time.sleep(0.01) # Default tiny sleep

    def process_loop(self):
        if self.has_downstream:
            self.wait_for_downstream()
        while self.running:
            try:
                tuple_data = self.input_queue.get(timeout=1)
                
                tuple_id = tuple_data.get('id')
                root_id = tuple_data.get('root_id', tuple_id)
                upstream_sender = tuple_data.get('from_task')
                if upstream_sender:
                    with self.lock:
                        self.upstream_ack_map[root_id] = upstream_sender
                if self.exactly_once and root_id in self.processed_tuples:
                    # Duplicate detected
                    self.log(f"Duplicate tuple rejected: {root_id}")
                    if 'origin' in tuple_data:
                         self.send_ack(tuple_data['origin'], tuple_id)
                    continue # Duplicate, but acked
                
                # Process
                if self.operator is None:
                    self.log(f"ERROR: No operator loaded for task {self.task_id}")
                    continue

                # Write-ahead log before emitting to downstream to survive crashes
                if self.exactly_once and root_id is not None:
                    with self.lock:
                        if root_id not in self.processed_tuples:
                            self.processed_tuples.add(root_id)
                            self.append_wal_entry(root_id)
                
                results = self.operator.process(tuple_data['key'], tuple_data['value'], self.op_args)
                
                # Send to downstream
                if self.downstream_sockets:
                    for res_key, res_val in results:
                        out_tuple = {
                            'id': root_id,
                            'root_id': root_id,
                            'key': res_key,
                            'value': res_val,
                            'origin': self.task_id,
                            'from_task': self.task_id
                        }
                        self.log(f"Emitting tuple {root_id} -> {res_key}")
                        self.send_downstream(out_tuple)
                else:
                    # Sink Logic (Last Stage)
                    for res_key, res_val in results:
                        # [修改] 优化输出格式，支持无 Key 输出
                        if res_key is None or res_key == "":
                            out_str = f"{res_val}"
                        else:
                            out_str = f"{res_key}, {res_val}"
                            
                        # Output to console
                        print(f"Output: {out_str}")
                        self.log(f"Output tuple: {out_str}")
                        
                        # Append to HyDFS file
                        # [修改] 加上换行符，确保 HyDFS 文件格式正确
                        val_str = f"{out_str}\n"
                        self.buffer_output(val_str)
                
                # Send Ack upstream
                if 'origin' in tuple_data:
                    self.send_ack(tuple_data['origin'], tuple_id)
                    
                self.tuples_processed += 1
                
            except queue.Empty:
                continue
            except Exception as e:
                self.log(f"Process error: {e}")
                traceback.print_exc()

    def send_downstream(self, tuple_data):
        if self.has_downstream and not self.downstream_sockets:
            self.wait_for_downstream()
        sock = None
        target_id = None
        
        # 1. 选路 (Routing) - 必须加锁，因为 update_downstream 可能会同时修改 sockets 字典
        with self.lock:
            if self.has_downstream and not self.downstream_sockets:
                return
            if not self.downstream_sockets:
                return

            # 计算稳定哈希目标（使用 MD5 保证跨进程一致）
            key_bytes = str(tuple_data['key']).encode('utf-8')
            key_hash = int(hashlib.md5(key_bytes).hexdigest(), 16)
            # 安全地获取 keys 列表
            sorted_targets = sorted(list(self.downstream_sockets.keys())) 
            target_idx = key_hash % len(sorted_targets)
            target_id = sorted_targets[target_idx]
            sock = self.downstream_sockets[target_id]

            # 2. Exactly-once 记录 - 必须在发送意图确定后记录
            # 放在同一个锁内是安全的，避免 pending_tuples 和 sockets 状态不一致
            if self.exactly_once and 'id' in tuple_data:
                 self.pending_tuples[tuple_data['id']] = (time.time(), tuple_data)

        # 3. 发送 (Sending) - 建议放在锁外面
        # 放在锁外是为了性能（I/O 操作不占用锁），防止阻塞控制线程（如心跳或拓扑更新）
        if sock:
            try:
                protocol.send_msg(sock, protocol.MSG_TYPE_DATA, tuple_data)
            except Exception as e:
                # 如果发送失败（比如 socket 刚被关闭），日志记录即可
                # Exactly-once 机制会在后续通过 pending_tuples 重试
                self.log(f"Failed to send to {target_id}: {e}")

    def send_ack(self, target_task_id, tuple_id):
        # Send ack back to upstream
        if target_task_id in self.upstream_sockets:
            sock = self.upstream_sockets[target_task_id]
            protocol.send_msg(sock, protocol.MSG_TYPE_ACK, {'id': tuple_id})

    def retransmission_loop(self):
        while self.running:
            time.sleep(1)
            now = time.time()
            resend_list = []
            with self.lock:
                for tid, (ts, data) in self.pending_tuples.items():
                    if now - ts > 1.0: # 1 second timeout
                        resend_list.append((tid, data))
            
            for tid, data in resend_list:
                self.log(f"Resending tuple {tid}")
                self.send_downstream(data)

if __name__ == "__main__":
    # Args: task_id, stage_id, op_exe, op_args, port, leader_ip, leader_port, hydfs_src, hydfs_dest, exactly_once 
    #       input_rate, log_file, hydfs_mp2_port, is_restart, run_id, has_downstream
    if len(sys.argv) < 11:
        print("Usage: task_manager.py ...")
        sys.exit(1)
        
    tm = TaskManager(
        sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]),
        sys.argv[6], int(sys.argv[7]), sys.argv[8], sys.argv[9], sys.argv[10] == 'True',
        float(sys.argv[11]) if len(sys.argv) > 11 else 0,
        sys.argv[12] if len(sys.argv) > 12 else None,
        int(sys.argv[13]) if len(sys.argv) > 13 else 5000,
        sys.argv[14] == 'True' if len(sys.argv) > 14 else False,  # is_restart flag
        int(sys.argv[15]) if len(sys.argv) > 15 else None,  # run_id (stable per RainStorm run)
        sys.argv[16].lower() == 'true' if len(sys.argv) > 16 else True  # has_downstream
    )
    tm.start()
    
    while True:
        time.sleep(1)
