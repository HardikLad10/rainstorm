

import asyncio
import os
import time
import json
import shutil
import logging
from collections import defaultdict

try:
    import aiofiles
except ImportError:
    aiofiles = None

try:
    import grpc
except ImportError:
    grpc = None

# Import MP3 components
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))

try:
    from MP3 import dfs_pb2
    from MP3 import dfs_pb2_grpc
    from MP3.DFSHandler import DFSHandlerServicer, parse_node_id
except ImportError:
    dfs_pb2 = None
    dfs_pb2_grpc = None
    DFSHandlerServicer = None
    parse_node_id = None

from MP3.utils import find_successor, compare_appends

class HyDFSAdapter:
    def __init__(self, membership_daemon, ip, port):
        """
        Adapts Membership Daemon to work with HyDFS logic.
        """
        self.membership_daemon = membership_daemon
        self.ip = ip
        self.port = str(port)
        self.node_id = f"{ip}:{port}" # identifier in the ring
        
        # HyDFS specifics
        self.local_dir = f"storage_{self.ip}_{self.port}"
        try:
            os.makedirs(self.local_dir, exist_ok=True)
            if not os.path.exists(self.local_dir):
                raise OSError(f"Failed to create storage directory: {self.local_dir}")
            if not os.path.isdir(self.local_dir):
                raise OSError(f"Storage path exists but is not a directory: {self.local_dir}")
            # Verify write permissions
            test_file = os.path.join(self.local_dir, ".test_write")
            try:
                with open(test_file, 'w') as f:
                    f.write("test")
                os.remove(test_file)
            except Exception as e:
                raise OSError(f"Storage directory not writable: {self.local_dir} - {e}")
            print(f"[HyDFS] Storage directory ready: {os.path.abspath(self.local_dir)}")
        except Exception as e:
            print(f"[HyDFS] CRITICAL ERROR: Cannot create/access storage directory {self.local_dir}: {e}")
            raise
            
        self.file_locks = defaultdict(asyncio.Lock)
        self.num_replicas = 3 # Default for HyDFS
        self.local_counter = 0
        self.re_replication_time = None
        self.start_bandwidth = 0
        self.log_path = f"hydfs_{self.port}.log"
        
        # Asyncio synchronization - will be initialized in run() after event loop is set
        self.member_change_event = None
        self.member_change_lock = None
        self.member_change_counter = 0
        self.prev_member_state = {} # {id: status}

        # self.fd object for DFSHandler
        self.fd = self

    @property
    def membership_list(self):
        """
        Expose membership list in format expected by HyDFS logic:
        {id: {'status': ...}}
        """
        m_list = {}
        with self.membership_daemon.lock:
            for m_id, m in self.membership_daemon.members.items():
                m_list[m_id] = {'status': m.status.upper()} # HyDFS expects UPPERCASE
        return m_list

    async def monitor_membership_list(self):
        """
        Polls Membership Daemon for changes.
        """
        self.prev_member_state = {
            node_id: data["status"]
            for node_id, data in self.membership_list.items()
        }
        
        while True:
            await asyncio.sleep(1)
            
            current_state = {
                node_id: data["status"]
                for node_id, data in self.membership_list.items()
            }
            
            # Detect Failures
            new_failures = {
                node_id for node_id, status in current_state.items()
                if status == "FAILED" and self.prev_member_state.get(node_id) in ("ALIVE", "SUSPECTED")
            }
            
            # Detect Joins
            new_joins = False
            if len(current_state) > len(self.prev_member_state):
                 # New IDs appeared
                 new_joins = True
            
            # Also check if existing node status changed to alive (rejoin?)
            for nid, status in current_state.items():
                if status == "ALIVE" and self.prev_member_state.get(nid) not in ["ALIVE", "SUSPECTED"]:
                    pass 

            if new_failures or new_joins:
                async with self.member_change_lock:
                    self.member_change_counter += 1
                    self.member_change_event.set()
                print(f"[HyDFS] Membership Change Detected. Failures: {new_failures}, Joins: {new_joins}")

            self.prev_member_state = current_state

    async def fail_event_handler(self):
        while True:
            await self.member_change_event.wait()

            while True:
                async with self.member_change_lock:
                    if self.member_change_counter == 0:
                        self.member_change_event.clear()
                        break
                    self.member_change_counter -= 1
                await self.update_change()

    async def update_change(self):
        """
        Rebalance Logic (Adapted from nodeHyDFS.py)
        """
        if not grpc or not aiofiles:
             # Cannot rebalance without grpc or aiofiles
             return

        # print("[HyDFS] Starting Rebalance...")
        start_time = time.time()
        self.re_replication_time = start_time
        self.start_bandwidth = 0

        files_to_delete = []

        alive_nodes = {
            node_id: data for node_id, data in self.membership_list.items()
            if data.get("status") in ("ALIVE", "SUSPECTED")
        }
        
        # Need list of keys for find_successor
        alive_keys = list(alive_nodes.keys())

        try:
            for fname in os.listdir(self.local_dir):
                # print(f"[HyDFS Rebalance] Analyzing {fname}")
                file_path = os.path.join(self.local_dir, fname)
                if not os.path.isdir(file_path): continue # Skip metadata files if mixed
                
                # find_successor(dict, fname) works because it iterates keys
                new_replicas = find_successor(alive_nodes, fname, min(self.num_replicas, len(alive_nodes) - 1))
                if not new_replicas: continue

                primary_replica = new_replicas[0]

                if primary_replica == self.node_id:
                    # We are primary
                    meta_path = os.path.join(file_path, f"{fname}_metadata.json")
                    
                    try:
                        async with self.file_locks[fname]:
                            async with aiofiles.open(meta_path, "r") as f:
                                content = await f.read()
                                data = json.loads(content)
                            
                            data["replicas"] = new_replicas
                            
                            async with aiofiles.open(meta_path, "w") as f:
                                await f.write(json.dumps(data))
                    except Exception as e:
                        print(f"[HyDFS Error] Updating metadata for {fname}: {e}")
                
                else:
                    # Check if we are still a replica
                    if self.node_id not in new_replicas:
                        # We are NO LONGER replica for {fname}
                        files_to_delete.append(fname)
                    else:
                        # Update local metadata with new replica list
                        async with self.file_locks[fname]:
                            meta_path = os.path.join(file_path, f"{fname}_metadata.json")
                            if os.path.exists(meta_path):
                                async with aiofiles.open(meta_path, "r") as f:
                                    data = json.loads(await f.read())
                                
                                data["replicas"] = new_replicas
                                
                                async with aiofiles.open(meta_path, "w") as f:
                                    await f.write(json.dumps(data))

                        replicas_stored = data.get("replicas", [])
                        alive_replicas = [r for r in replicas_stored if r in alive_nodes]
                        
                        if alive_replicas and alive_replicas[0] == self.node_id:
                            # Initiating reconciliation for {fname} with Primary {primary_replica}
                            primary_ip, primary_port = parse_node_id(primary_replica)
                            
                            try:
                                async with grpc.aio.insecure_channel(f"{primary_ip}:{int(primary_port)+300}") as channel:
                                    dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                    resp = await dfs_stub.query_replicate(dfs_pb2.DFSQueryMsg(query=json.dumps({"filename": fname})))
                                    
                                primary_payload = json.loads(resp.response)
                                primary_appends = primary_payload['append_log']
                                
                                # Clean format
                                for entry in primary_appends:
                                    if isinstance(entry['client_vm'], list): entry['client_vm'] = "_".join(entry['client_vm'])

                                my_appends = data["append_log"]
                                for entry in my_appends:
                                    if isinstance(entry['client_vm'], list): entry['client_vm'] = "_".join(entry['client_vm'])

                                _, missing_in_primary = compare_appends(primary_appends, my_appends)
                                
                                if missing_in_primary:
                                    payload_to_send = {
                                        "filename": fname,
                                        "replicas": new_replicas,
                                        "missing_in_replica": missing_in_primary,
                                        "chunks": {}
                                    }
                                    
                                    for missing_chunk in missing_in_primary:
                                        client_vm = missing_chunk['client_vm']
                                        if isinstance(client_vm, list): client_vm = "_".join(client_vm)
                                        client_vm = client_vm.replace(':', '_') # Sanitize
                                        
                                        chunk_name = f"{client_vm}_{missing_chunk['counter']}_chunk"
                                        chunk_path = os.path.join(self.local_dir, fname, chunk_name)
                                        if os.path.exists(chunk_path):
                                            payload_to_send["chunks"][chunk_name] = chunk_path
                                    
                                    # Send GRPC (Simplified assume existing handled)
                                    pass
                                    
                            except Exception as e:
                                print(f"[HyDFS Error] Reconciliation failed: {e}")

        except Exception as e:
            print(f"[HyDFS Error] Rebalance loop: {e}")

        # Handle deletions
        for file_dir in files_to_delete:
            async with self.file_locks[file_dir]:
                tomb_path = os.path.join(self.local_dir, file_dir, "tombstone")
                try:
                    async with aiofiles.open(tomb_path, "w") as f: pass
                except: pass
                
        asyncio.create_task(self.cleanup_files(files_to_delete))

    async def cleanup_files(self, files_to_delete):
        await asyncio.sleep(5.0)
        for file_dir in files_to_delete:
            async with self.file_locks[file_dir]:
                file_path = os.path.join(self.local_dir, file_dir)
                if os.path.exists(file_path):
                    shutil.rmtree(file_path, ignore_errors=True)

    async def background_merge(self):
        while True:
            await asyncio.sleep(5)
            pass

    async def run(self):
        # Initialize asyncio primitives in the correct event loop
        self.member_change_event = asyncio.Event()
        self.member_change_lock = asyncio.Lock()
        
        # DISABLED failure monitoring - assume nodes don't fail for demo
        tasks = [
            # self.monitor_membership_list(),  # DISABLED
            # self.fail_event_handler(),       # DISABLED
            self.background_merge()
        ]
        
        if grpc and DFSHandlerServicer:
            # Verify storage directory exists before starting server
            if not os.path.exists(self.local_dir) or not os.path.isdir(self.local_dir):
                raise RuntimeError(f"Storage directory {self.local_dir} does not exist or is not a directory!")
            
            # Start GRPC Server
            server = grpc.aio.server()
            dfs_pb2_grpc.add_DFSHandlerServicer_to_server(DFSHandlerServicer(self), server)
            # Port = int(self.port) + 300
            grpc_port = int(self.port) + 300
            server.add_insecure_port(f"0.0.0.0:{grpc_port}")
            await server.start()
            print(f"[HyDFS] Server started on 0.0.0.0:{grpc_port}")
            print(f"[HyDFS] Storage directory: {os.path.abspath(self.local_dir)}")
            tasks.append(server.wait_for_termination())
        else:
            print("[HyDFS] Warning: gRPC not found. File transfer disabled. Membership only.")
            
        await asyncio.gather(*tasks)

def run_hydfs_server(membership_daemon, ip, port):
    adapter = HyDFSAdapter(membership_daemon, ip, port)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(adapter.run())
    except KeyboardInterrupt:
        pass
