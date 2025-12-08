# Standard Python Libraries
import argparse
import asyncio
import time
import json
import struct
import hashlib
import os
import shutil
from aioconsole import ainput, aprint
from collections import defaultdict
import time
import aiofiles
import yaml

# Our Local Files
from nodeSWIM import Node
from udp_server_ack import ServerProtocol
from config_SWIM import *
from utils import *

# gRPC imports
import grpc
import query_pb2
import query_pb2_grpc
import dfs_pb2
import dfs_pb2_grpc
from DFSHandler import DFSHandlerServicer

class NodeHyDFS:
    """
    Functions for a node part of the HyDFS
    """

    def __init__(self, ip, port, node_id, role="regular"):
        """Constructor"""

        # failure detection
        self.fd = Node(node_id=node_id, host=ip, port=port, role=role)
        self.fd_task = None
        self.member_change_event = asyncio.Event()
        self.member_change_counter = 0
        self.member_change_lock = asyncio.Lock()
        self.prev_member_state = {
            node_id: data["status"]
            for node_id, data in self.fd.membership_list.items()
        }

        # node information
        self.ip = ip
        self.port = port
        self.node_id = node_id
        self.file_locks = defaultdict(asyncio.Lock)
        self.demo_dir = "demo_files"
        self.config_file = "configs/config_remote.yaml"

        # HyDFS parameters
        self.local_dir = f"storage_{node_id.split('_')[0]}_{node_id.split('_')[1]}"
        os.makedirs(self.local_dir, exist_ok=True)  # local directory for this node
        self.num_replicas = 2
        self.local_counter = 0
        self.re_replication_time = None
        self.start_bandwidth = 0

        # Report Logging
        os.makedirs("logs_report", exist_ok = True)
        self.log_path = os.path.join("logs_report", self.node_id)

    async def read_from_user(self):
        """
        Reads inputs from the user. Sends these inputs 
        to the query server for failure detection or
        to DFSHandler servers for other nodes based on 
        the command specified by the user.
        """

        while True:

            # obtain the cmd
            cmd = await ainput('Enter command ')
            await aprint(f"Command: {cmd}")
            
            # handling query to the failure node system
            if cmd.strip() in ["list_mem", "list_self", "display_suspects", "display_protocol"]:
                async with grpc.aio.insecure_channel(f"{self.ip}:{str(int(self.port)+200)}") as channel:
                    query_stub = query_pb2_grpc.QueryHandlerStub(channel)
                    result = await query_stub.query(query_pb2.QueryMsg(query=cmd.strip()))
                    await aprint(f"Result returned: {result.response}")

            # these queries are sent to the HyDFS servers
            else:   
                cmd_name = cmd.split(" ")[0]
                if cmd_name == "create":
                    try:
                        local_fname = cmd.split(" ")[1]
                        hydfs_fname = cmd.split(" ")[2]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                    succ_ip = successor_nodes[0].split("_")[0]
                    succ_port = successor_nodes[0].split("_")[1]

                    # initializing the contents of the metadata for create
                    metadata = {
                        "filename": hydfs_fname,
                        "replicas": successor_nodes,
                        "append_log": []
                    }

                    metadata["append_log"].append({
                        "client_vm": self.node_id.split("_")[:-1],
                        "counter": self.local_counter,
                    })

                    # Check to see if the file exists locally
                    if not os.path.exists(local_fname):
                        await aprint(f"No local file: {local_fname}")
                        continue

                    # monotonically increases, to track per-client append order
                    self.local_counter += 1

                    async def generate_file_stream(metadata, local_fname):
                        """Streams the contents of the metadata and file"""
                        # Send metadata first
                        yield dfs_pb2.DFSCreateMsg(metadata_json=json.dumps(metadata))

                        # Then send file data in chunks (no lock needed, local filename)
                        async with aiofiles.open(local_fname, "rb") as f:
                            while True:
                                chunk = await f.read(1024 * 1024)
                                if not chunk:
                                    break
                                yield dfs_pb2.DFSCreateMsg(content=chunk)

                    # sending the create file query to the file system, sent to the primary replica
                    try:
                        async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                            dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                            stream = generate_file_stream(metadata, local_fname)
                            result = await dfs_stub.create_file(stream)
                            await aprint("File created succesfully!")
                    except Exception as e:
                        await aprint(f"Creating the file failed!")
                
                elif cmd_name == "demo_create": # create command for the demo 
                    try:
                        files_ids = [cmd.split(" ")[1], cmd.split(" ")[2], cmd.split(" ")[3], cmd.split(" ")[4], cmd.split(" ")[5]]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    for file_id in files_ids:
                        hydfs_fname = f"business_{file_id}.txt"
                        local_fname = os.path.join(self.demo_dir, hydfs_fname)

                        # obtain all the replicas
                        successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                        succ_ip = successor_nodes[0].split("_")[0]
                        succ_port = successor_nodes[0].split("_")[1]

                        # initializing the contents of the metadata for create
                        metadata = {
                            "filename": hydfs_fname,
                            "replicas": successor_nodes,
                            "append_log": []
                        }

                        metadata["append_log"].append({
                            "client_vm": self.node_id.split("_")[:-1],
                            "counter": self.local_counter,
                        })

                        # Check to see if the file exists locally
                        if not os.path.exists(local_fname):
                            await aprint(f"No local file: {local_fname}")
                            continue

                        # monotonically increases, to track per-client append order
                        self.local_counter += 1

                        async def generate_file_stream(metadata, local_fname):
                            """Streams the contents of the metadata and file"""
                            # Send metadata first
                            yield dfs_pb2.DFSCreateMsg(metadata_json=json.dumps(metadata))

                            # Then send file data in chunks (no lock needed, local filename)
                            async with aiofiles.open(local_fname, "rb") as f:
                                while True:
                                    chunk = await f.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    yield dfs_pb2.DFSCreateMsg(content=chunk)

                        # sending the create file query to the file system, sent to the primary replica
                        try:
                            async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                stream = generate_file_stream(metadata, local_fname)
                                result = await dfs_stub.create_file(stream)
                                await aprint("File created succesfully!")
                        except Exception as e:
                            await aprint(f"Creating the file failed!")

                elif cmd_name == "preload": # for report purposes
                    local_dir = "report_files/rebalance/file_size_128_KB"
                    for file in os.listdir(local_dir)[:200]:
                        local_fname = os.path.join(local_dir, file)
                        hydfs_fname = file

                        await aprint(f"Creating file: {local_fname}")

                        # obtain all the replicas
                        alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                        successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                        succ_ip = successor_nodes[0].split("_")[0]
                        succ_port = successor_nodes[0].split("_")[1]

                        # initializing the contents of the metadata for create
                        metadata = {
                            "filename": hydfs_fname,
                            "replicas": successor_nodes,
                            "append_log": []
                        }

                        metadata["append_log"].append({
                            "client_vm": self.node_id.split("_")[:-1],
                            "counter": self.local_counter,
                        })

                        # monotonically increases, to track per-client append order
                        self.local_counter += 1

                        async def generate_file_stream(metadata, local_fname):
                            """Streams the contents of the metadata and file"""
                            # Send metadata first
                            yield dfs_pb2.DFSCreateMsg(metadata_json=json.dumps(metadata))

                            # Then send file data in chunks (no lock needed, local filename)
                            async with aiofiles.open(local_fname, "rb") as f:
                                while True:
                                    chunk = await f.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    yield dfs_pb2.DFSCreateMsg(content=chunk)
                    
                        # sending the create file query to the file system, sent to the primary replica
                        async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                            dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                            stream = generate_file_stream(metadata, local_fname)
                            result = await dfs_stub.create_file(stream)
                            await aprint("File created succesfully!")
                        
                        await asyncio.sleep(0.5)

                elif cmd_name == "append":
                    try:
                        local_fname = cmd.split(" ")[1]
                        hydfs_fname = cmd.split(" ")[2]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                    succ_ip = successor_nodes[0].split("_")[0]
                    succ_port = successor_nodes[0].split("_")[1]

                    if not os.path.exists(local_fname):
                        await aprint(f"FAILED: File Not Found '{local_fname}'. Cannot append.")
                        continue
                    else:
                        # metadata to be sent to primary replica as part of the append
                        metadata = {
                            "filename": hydfs_fname,
                            "append_log": []
                        }

                        metadata["append_log"].append({
                            "client_vm": self.node_id.split("_")[:-1],
                            "counter": self.local_counter
                        })

                        self.local_counter += 1

                        async def generate_file_stream(metadata, local_fname):
                            """Streams the contents of the metadata and file"""
                            # Send metadata first
                            yield dfs_pb2.DFSAppendMsg(metadata_json=json.dumps(metadata))

                            # Then send file data in chunks (no lock needed, local file)
                            async with aiofiles.open(local_fname, "rb") as f:
                                while True:
                                    chunk = await f.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    yield dfs_pb2.DFSAppendMsg(content=chunk)
                    
                        # send all of these contents to the primary replica
                        try:
                            async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                stream = generate_file_stream(metadata, local_fname)
                                result = await dfs_stub.append_file(stream)
                                await aprint(f"Append initiated succesfully!")
                        except Exception as e:
                            await aprint(f"Append failed to initiate")

                elif cmd_name == "demo_append": # append command for the demo
                    try:
                        local_file_id = cmd.split(" ")[1]
                        hydfs_file_id = cmd.split(" ")[2]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    local_fname = f"demo_files/business_{local_file_id}.txt"
                    hydfs_fname = f"business_{hydfs_file_id}.txt"

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                    succ_ip = successor_nodes[0].split("_")[0]
                    succ_port = successor_nodes[0].split("_")[1]

                    if not os.path.exists(local_fname):
                        await aprint(f"FAILED: File Not Found '{local_fname}'. Cannot append.")
                        continue
                    else:
                        # metadata to be sent to primary replica as part of the append
                        metadata = {
                            "filename": hydfs_fname,
                            "append_log": []
                        }

                        metadata["append_log"].append({
                            "client_vm": self.node_id.split("_")[:-1],
                            "counter": self.local_counter
                        })

                        self.local_counter += 1

                        async def generate_file_stream(metadata, local_fname):
                            """Streams the contents of the metadata and file"""
                            # Send metadata first
                            yield dfs_pb2.DFSAppendMsg(metadata_json=json.dumps(metadata))

                            # Then send file data in chunks (no lock needed, local file)
                            async with aiofiles.open(local_fname, "rb") as f:
                                while True:
                                    chunk = await f.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    yield dfs_pb2.DFSAppendMsg(content=chunk)
                    
                        # send all of these contents to the primary replica
                        try:
                            async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                stream = generate_file_stream(metadata, local_fname)
                                result = await dfs_stub.append_file(stream)
                                await aprint(f"Append initiated succesfully!")
                        except Exception as e:
                            await aprint(f"Append failed to initiate")
                
                elif cmd_name == "merge":   # explicit merge
                    try:
                        # hash the file
                        hydfs_fname = cmd.split(" ")[1]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                    primary_replica = successor_nodes[0]
                    primary_ip = successor_nodes[0].split("_")[0]
                    primary_port = successor_nodes[0].split("_")[1]

                    # contact the primary replica to initiate the merge
                    try:
                        async with grpc.aio.insecure_channel(f"{primary_ip}:{str(int(primary_port)+300)}") as channel:
                            dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                            metadata_to_send = {"filename": hydfs_fname}
                            result = await dfs_stub.merge_file(dfs_pb2.DFSQueryMsg(query=json.dumps(metadata_to_send)))
                            await aprint(f"Explicit merge completed succesfully!")
                    except Exception as e:
                        await aprint(f"Merge failed to initiate!")

                elif cmd.split(" ")[0] == "get":
                    try:
                        hydfs_fname = cmd.split(" ")[1]
                        local_fname = cmd.split(" ")[2]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    pass_flag = False

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) -1))

                    # simple query of just the file name
                    metadata_to_send = json.dumps({
                        "filename": hydfs_fname
                    })

                    # contact all the replicas until one responds
                    for successor in successor_nodes:
                        succ_ip = successor.split("_")[0]
                        succ_port = successor.split("_")[1]

                        try:
                            async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                result_stream = dfs_stub.get_file(dfs_pb2.DFSQueryMsg(query=metadata_to_send))

                                chunks = []
                                async for chunk_avail in result_stream:
                                    if chunk_avail.content:
                                        chunks.append(chunk_avail.content)

                                if len(chunks) > 0:
                                    async with aiofiles.open(local_fname, "wb") as f:
                                        for chunk in chunks:
                                            await f.write(chunk)
                                    pass_flag = True
                                    break
                                else:
                                    print("Could not find the file!")
                        except Exception as e:
                            await aprint(f"Unexpected Exception for {succ_ip}:{str(int(succ_port)+300)}: {e}")
                    
                    if not pass_flag:
                        await aprint("FAILED: Unable to get file from successors")

                elif cmd.split(" ")[0] == "demo_get":   # get command for the demo
                    try:
                        hydfs_fname = f"business_{cmd.split(' ')[1]}.txt"
                        local_fname = cmd.split(" ")[2]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    pass_flag = False

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) -1))

                    # simple query of just the file name
                    metadata_to_send = json.dumps({
                        "filename": hydfs_fname
                    })

                    # contact all the replicas until one responds
                    for successor in successor_nodes:
                        succ_ip = successor.split("_")[0]
                        succ_port = successor.split("_")[1]

                        try:
                            async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                result_stream = dfs_stub.get_file(dfs_pb2.DFSQueryMsg(query=metadata_to_send))

                                chunks = []
                                async for chunk_avail in result_stream:
                                    if chunk_avail.content:
                                        chunks.append(chunk_avail.content)

                                if len(chunks) > 0:
                                    async with aiofiles.open(local_fname, "wb") as f:
                                        for chunk in chunks:
                                            await f.write(chunk)
                                    pass_flag = True
                                    break
                                else:
                                    print("Could not find the file!")
                        except Exception as e:
                            await aprint(f"Unexpected Exception for {succ_ip}:{str(int(succ_port)+300)}: {e}")
                    
                    if not pass_flag:
                        await aprint("FAILED: Unable to get file from successors")

                elif cmd_name == "ls":
                    try:
                        hydfs_fname = cmd.split(" ")[1]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    file_id, node_ids = get_ids(alive_nodes, hydfs_fname)

                    # obtain all the nodes
                    all_nodes = [k for k, v in alive_nodes.items()]
                    present = []

                     # contact all the nodes until one responds
                    for replica in all_nodes:
                        replica_ip = replica.split("_")[0]
                        replica_port = replica.split("_")[1]

                        metadata_to_send = json.dumps({
                            "filename": hydfs_fname
                        })
            
                        try:
                            async with grpc.aio.insecure_channel(f"{replica_ip}:{str(int(replica_port)+300)}") as channel:
                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                result = await dfs_stub.query_exists(dfs_pb2.DFSQueryMsg(query=metadata_to_send))
                                result_data = json.loads(result.response)
                                if result_data['Result'] == True:
                                    present.append((replica_ip, replica_port))
                        except Exception as e:
                            await aprint(f"Could not contact the node: {e}")

                    ports_present = {port for _, port in present}
                    present_nodes = [(node, hash_val) for hash_val, node in node_ids if node.split("_")[1] in ports_present]

                    await aprint(f"File ID: {file_id}")
                    for node, hash_val in present_nodes:
                        await aprint(f"Node ID: {node} (Ring ID: {hash_val})")

                elif cmd_name == "list_mem_ids":
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    node_ids = get_ids(alive_nodes)

                    for hash_val, node in node_ids:
                        await aprint(f"Node ID: {node} (Ring ID: {hash_val})")

                elif cmd_name == "liststore":
                    for file_dir in os.listdir(self.local_dir):
                        alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                        file_hash, id = get_ids(alive_nodes, file_dir)
                        await aprint(f"File: {file_dir} w/ ID {file_hash}")
                
                elif cmd_name == "getfromreplica":  # for the demo

                    with open(self.config_file, "r") as f:
                        mapping = yaml.safe_load(f)

                    try:
                        vm_addr = mapping["nodes"][int(cmd.split(" ")[1])]
                        hydfs_fname = f"business_{cmd.split(' ')[2]}.txt"
                        local_fname = cmd.split(" ")[3]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    try:
                        vm_ip = vm_addr.split("_")[0]
                        vm_port = vm_addr.split("_")[1]
                    except Exception as e:
                        await aprint(f"Invalid format for VM request")
                        continue

                    # simple query of just the file name
                    metadata_to_send = json.dumps({
                        "filename": hydfs_fname
                    })

                    try:
                        async with grpc.aio.insecure_channel(f"{vm_ip}:{str(int(vm_port)+300)}") as channel:
                            dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                            result_stream = dfs_stub.get_file(dfs_pb2.DFSQueryMsg(query=metadata_to_send))

                            async with aiofiles.open(local_fname, "wb") as f:   # no lock needed (local file)
                                async for arrived_chunk in result_stream:
                                    await f.write(arrived_chunk.content)

                    except Exception as e:
                        await aprint(f"Could not get the file!")

                elif cmd_name == "multi_append":    # for the demo
                    
                    with open(self.config_file, "r") as f:
                        mapping = yaml.safe_load(f)

                    try:
                        hydfs_fname = f"business_{cmd.split(' ')[1]}.txt"
                        node_file_list = cmd.split(" ")[2:]
                    except Exception as e:
                        await aprint(f"Invalid Arguments")
                        continue

                    node_file_dict = dict(zip([mapping["nodes"][int(node)] for node in node_file_list[::2]], node_file_list[1::2]))

                    all_tasks = []

                    # loop through dictionary and check if node_id exists in membership list
                    for node_id, file in node_file_dict.items():
                        alive_nodes = [
                            node for node, data in self.fd.membership_list.items()
                            if data.get("status") in ('ALIVE', 'SUSPECTED')
                        ]

                        if any(node.startswith(node_id) for node in alive_nodes):
                            ip = node_id.split("_")[0]
                            port = node_id.split("_")[1]

                            metadata_to_send = json.dumps({
                                "hydfs_file": hydfs_fname,
                                "local_file": f"demo_files/business_{file}.txt"
                            })

                            async def send_request(ip, port, metadata_to_send):
                                # sending the append query to that host
                                try:
                                    async with grpc.aio.insecure_channel(f"{ip}:{str(int(port)+300)}") as channel:
                                        dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                        result = await dfs_stub.multi_append(dfs_pb2.DFSQueryMsg(query=metadata_to_send))
                                except Exception as e:
                                    await aprint(f"Unable to send append request: {e}")

                            task = asyncio.create_task(send_request(ip, port, metadata_to_send))
                            all_tasks.append(task)

                    await asyncio.gather(*all_tasks)
                    await aprint("All multiappends completed!")
                else:
                    await aprint(f"Could not recognize the command: {cmd}")
    
    async def monitor_membership_list(self):
        """
        Monitors the membership list for changes.
        When a change occurs failure or join), it
        sets an event as such to indicate it.
        """
        
        while True:
            await asyncio.sleep(1)

            current_state = {
                node_id: data["status"]
                for node_id, data in self.fd.membership_list.items()
            }

            new_failures = {
                node_id for node_id, status in current_state.items()
                if status == "FAILED" and self.prev_member_state.get(node_id) in ("ALIVE", "SUSPECTED")
            }

            new_joins = False
            if len(current_state) > len(self.prev_member_state):
                new_joins = True

            if new_failures or new_joins:
                async with self.member_change_lock:
                    self.member_change_counter += 1
                    self.member_change_event.set()
                
                await aprint("New Failure/Join Detected!")
    
            self.prev_member_state = current_state
    
    async def fail_event_handler(self):
        """
        Waits on the failed event to be set,
        calls a helper to handle the failure,
        clears the event to listen for new failures.
        """

        while True:
            await self.member_change_event.wait()

            while True:
                async with self.member_change_lock:
                    if self.member_change_counter == 0:
                        self.member_change_event.clear()
                        break
                    self.member_change_counter -= 1 # handles 2 simultaneous failures (if they get registered separately)
                await self.update_change()

            await aprint("Done handling failures!")
    
    async def update_change(self):
        """
        Main logic for handling failures and joins
        """
        
        start_time = time.time()
        self.re_replication_time = start_time
        self.start_bandwidth = 0

        files_to_delete = []    # these will be deleted at the end

        alive_nodes = [
            node_id for node_id, data in self.fd.membership_list.items()
            if data.get("status") in ("ALIVE", "SUSPECTED")
        ]

        for fname in os.listdir(self.local_dir):
            await aprint(f"[Rebalance] Analyzing file {fname}")
            file_path = os.path.join(self.local_dir, fname)
            
            # obtain the new replicas after the failure and identify the new primary owner
            new_replicas = find_successor(alive_nodes, fname, min(self.num_replicas, len(alive_nodes) - 1))
            primary_replica = new_replicas[0]
            primary_ip = primary_replica.split("_")[0]
            primary_port = primary_replica.split("_")[1]

            await aprint(f"[Rebalance] New primary replica is {primary_ip}:{primary_port}")

            # check if we are the new primary owner of the file
            if primary_replica == self.node_id:
                await aprint(f"We are the new primary owner of {fname}")

                # update metadata to reflect new successors (need lock, updating local directory)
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
                    print(f"Error trying to access file: {e}")
                    
            else:
                # check if we are no longer a replica at all
                if self.node_id not in new_replicas:
                    await aprint(f"We are no longer a replica for file {fname}")
                    files_to_delete.append(fname)   # to be deleted
                else:
                    # load the json meta data for this file (need lock for read as well)
                    async with self.file_locks[fname]:
                        meta_path = os.path.join(file_path, f"{fname}_metadata.json")
                        async with aiofiles.open(meta_path, "r") as f:
                            content = await f.read()
                            data = json.loads(content)

                        replicas_stored = data["replicas"]
                        alive_replicas = [replica for replica in replicas_stored if replica in alive_nodes]

                        # update the meta data info to set the new replicas
                        meta_path = os.path.join(file_path, f"{fname}_metadata.json")
                        async with aiofiles.open(meta_path, "r") as f:
                            content = await f.read()
                            data = json.loads(content)

                        data["replicas"] = new_replicas

                        async with aiofiles.open(meta_path, "w") as f:
                            await f.write(json.dumps(data))

                    # left-most replica of old replicas list sends gRPC to new primary replica
                    if alive_replicas[0] == self.node_id:
                        await aprint(f"We are the closest alive replica for file {fname}")

                        # ask for the append log from the new primary replica
                        async with grpc.aio.insecure_channel(f"{primary_ip}:{str(int(primary_port)+300)}") as channel:
                            dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                            resp = await dfs_stub.query_replicate(dfs_pb2.DFSQueryMsg(query=json.dumps({"filename": fname})))
                        primary_payload = json.loads(resp.response)
                        primary_appends = primary_payload['append_log']   
                        
                        # cleaning up the append logs
                        for entry in primary_appends:
                            if isinstance(entry['client_vm'], list):
                                entry['client_vm'] = "_".join(entry['client_vm'])
                        
                        my_appends = data["append_log"]
                        # cleaning up my_appends
                        for entry in my_appends:
                            if isinstance(entry['client_vm'], list):
                                entry['client_vm'] = "_".join(entry['client_vm'])

                        _, missing_in_primary = compare_appends(primary_appends, my_appends)

                        # make a connection to primary server to send its missing chunks
                        if len(missing_in_primary) > 0:
                            async with grpc.aio.insecure_channel(f"{primary_ip}:{str(int(primary_port)+300)}") as channel:
                                payload_to_send = {
                                    "filename": fname,
                                    "replicas": data["replicas"],
                                    "missing_in_replica": missing_in_primary,
                                    "chunks": {}  # all actual chunk data stored here
                                }

                                # Sending missing chunks to the primary
                                for missing_chunk in missing_in_primary:
                                    chunk_name = f"{missing_chunk['client_vm']}_{missing_chunk['counter']}_chunk"
                                    chunk_path = os.path.join(self.local_dir, fname, chunk_name)
                                    payload_to_send["chunks"][chunk_name] = chunk_path  

                                async def generate_chunks_stream(payload):
                                    # Send metadata first
                                    meta_payload = payload.copy()
                                    meta_payload["chunks"] = {}
                                    yield dfs_pb2.DFSReplicateMsg(metadata_json=json.dumps(meta_payload))

                                    # stream the file contents in 1 MB blocks (need lock for read as well)
                                    async with self.file_locks[fname]:
                                        for chunk_name, chunk_path in payload["chunks"].items():
                                            # next yield the append chunk name
                                            chunk_header = {"chunk_name": chunk_name}
                                            yield dfs_pb2.DFSReplicateMsg(metadata_json=json.dumps(chunk_header))

                                            async with aiofiles.open(chunk_path, "rb") as f:
                                                while True:
                                                    chunk = await f.read(1024 * 1024)
                                                    if not chunk:
                                                        break
                                                    yield dfs_pb2.DFSReplicateMsg(content=chunk)

                                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                                stream = generate_chunks_stream(payload_to_send)
                                resp = await dfs_stub.send_chunks(stream)
                        
        # delete the directory representing the file to be deleted
        for file_dir in files_to_delete:
            async with self.file_locks[file_dir]:
                await aprint(f"Adding tombstone for file {file_dir} in our local directory")
                tomb_path = os.path.join(self.local_dir, file_dir, "tombstone")
                async with aiofiles.open(tomb_path, "w") as f:
                    pass
        
        asyncio.create_task(self.cleanup_files(files_to_delete))    # deleting files after some delay

    async def cleanup_files(self, files_to_delete):
        await asyncio.sleep(5.0)    # delay before deleting the file
        
        for file_dir in files_to_delete:
            async with self.file_locks[file_dir]:
                file_path = os.path.join(self.local_dir, file_dir)
                if os.path.exists(file_path):
                    try:
                        shutil.rmtree(file_path)
                        await aprint(f"Removing file {file_dir} from our local directory")
                    except Exception as e:
                        await aprint("Error occurred when deleting the file: {e}")
    
    async def background_merge(self):
        while True:

            # wait until the failed/join event is handled
            if self.member_change_event.is_set():
                await aprint("Background Merge Task Paused!")
                await asyncio.sleep(2.0)
                continue
            
            await asyncio.sleep(3.0)    # periodic
            
            try:
                for hydfs_fname in os.listdir(self.local_dir):
                    tomb_path = os.path.join(self.local_dir, hydfs_fname, "tombstone")
                    if os.path.exists(tomb_path):
                        await aprint("[Background Merge]: Skipping deleted file")
                        continue

                    # obtain all the replicas
                    alive_nodes = {k: v for k, v in self.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED')}
                    successor_nodes = find_successor(alive_nodes, hydfs_fname, min(self.num_replicas, len(alive_nodes) - 1))
                    primary_replica = successor_nodes[0]
                    primary_ip = successor_nodes[0].split("_")[0]
                    primary_port = successor_nodes[0].split("_")[1]

                    # skip the file since we are not the primary replica
                    if primary_replica != self.node_id:
                        continue

                    # contact the primary replica to initiate the merge (this should be us!)
                    async with grpc.aio.insecure_channel(f"{primary_ip}:{str(int(primary_port)+300)}") as channel:
                        dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                        metadata_to_send = {"cmd": "merge", "filename": hydfs_fname}
                        result = await dfs_stub.merge_file(dfs_pb2.DFSQueryMsg(query=json.dumps(metadata_to_send)))
                        # await aprint(f"Result returned after file creation: {result.response}")

                if self.re_replication_time:
                    end_time = time.time()
                    await aprint(f"Re-replication finished in {end_time-self.re_replication_time} seconds\nTotal bandwidth: {self.start_bandwidth}")

                    # write to a log file
                    async with aiofiles.open(self.log_path, "a") as f:
                        await f.write(f"Re-replication finished in {end_time-self.re_replication_time} seconds\nTotal bandwidth: {self.start_bandwidth}")

                    self.re_replication_time = None
                    self.start_bandwidth = 0

            except Exception as e:
                await aprint(f"Error happened during the background merge: {e}")

    async def run(self):
        loop = asyncio.get_running_loop()

        # UDP listener for this node (failure detection)
        transport, protocol = await loop.create_datagram_endpoint(
            lambda: ServerProtocol(self.fd, MSG_DROP_RATE, SUSPICIONS_ON),
            local_addr=(self.ip, int(self.port) + 100)
        )

        # Launch failure detection task
        self.fd_task = asyncio.create_task(self.fd.run())
        listener_task = asyncio.create_task(self.read_from_user())
        monitoring_task = asyncio.create_task(self.monitor_membership_list())
        fail_event_task = asyncio.create_task(self.fail_event_handler())
        background_merge_task = asyncio.create_task(self.background_merge())

        # start the dfs server
        dfs_server = grpc.aio.server()
        dfs_pb2_grpc.add_DFSHandlerServicer_to_server(DFSHandlerServicer(self), dfs_server)
        dfs_server.add_insecure_port(f"{self.ip}:{str(int(self.port)+ 300)}")
        await dfs_server.start()

        await asyncio.gather(
            self.fd_task, listener_task, monitoring_task, fail_event_task, background_merge_task
        )

async def main(ip, port, node_id):
    role = "introducer" if (ip == INTRODUCER_IP and port == INTRODUCER_PORT) else "regular"
    node_HyDFS = NodeHyDFS(ip, port, node_id, role)
    await node_HyDFS.run()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('ip_addr')
    parser.add_argument('port')
    args = parser.parse_args()

    current_timestamp = time.time()
    node_id = f"{args.ip_addr}_{args.port}_{current_timestamp}"

    asyncio.run(main(args.ip_addr, args.port, node_id))
    