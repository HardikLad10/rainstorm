# Standard Python Libraries
import json
import os
import shutil
from aioconsole import aprint
import aiofiles

# Our Local Files
from nodeSWIM import Node
from udp_server_ack import ServerProtocol
from config_SWIM import *
from utils import *

# gRPC imports
import grpc
import dfs_pb2
import dfs_pb2_grpc

def list_sorted_chunks(directory):
    """
    Sorts files by counter to preserve append order.
    Chunk format: {client_vm}_{counter}_chunk
    Used by get to return file contents in same order,
    preserving per-client append ordering.
    """

    files = [
        f for f in os.listdir(directory)
        if os.path.isfile(os.path.join(directory, f)) and not f.endswith(".json")
    ]

    def sort_key(fname):
        # Format: {client_vm}_{counter}_chunk
        # Example: tool_0_chunk, fa25-cs425-8901_1_chunk
        parts = fname.split("_")
        if len(parts) >= 3 and parts[-1] == "chunk":
            # Last part is "chunk", second-to-last is counter
            try:
                counter = int(parts[-2])  # parts[-2] is the counter
                return counter
            except (ValueError, IndexError):
                # Fallback: use filename as-is for sorting
                return (0, fname)
        else:
            # Old format or unexpected format - try to parse as old format
            try:
                if len(parts) >= 3:
                    port = int(parts[1])
                    chunk = int(parts[2])
                    return (port, chunk)
            except (ValueError, IndexError):
                pass
            # Ultimate fallback
            return (0, fname)

    return sorted(files, key=sort_key)

# Helper for parsing node IDs
def parse_node_id(node_id):
    # Supports IP:PORT-TS or IP_PORT_TS
    if ':' in node_id:
        parts = node_id.split(':')
        ip = parts[0]
        rest = parts[1]
        if '-' in rest:
            port = rest.split('-')[0]
        else:
            port = rest
    else:
        parts = node_id.split('_')
        ip = parts[0]
        port = parts[1]
    return ip, port

def sanitize_filename(name):
    return name.replace(':', '_')

class DFSHandlerServicer(dfs_pb2_grpc.DFSHandlerServicer):
    """Implements handler for functions associated with the Distributed File System"""

    def __init__(self, node):
        """Constructor"""
        self.node = node    # to keep track of membership list, local dir, info about node, etc.

    async def query_exists(self, request, context):
        """Handler for ls HyDFSfilename command"""

        received_metadata = json.loads(request.query)
        fname = received_metadata["filename"]
        save_dir = os.path.join(self.node.local_dir, fname)
        tomb_path = os.path.join(save_dir, "tombstone")

        if os.path.exists(save_dir) and not os.path.exists(tomb_path):
            payload_to_return = {'Result': True}
        else:
            payload_to_return = {'Result': False}
        
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

    async def write_create_contents(self, request_iterator):
        """
        Helper function called to receive a file. Saves
        the append blocks and metadata received. Assumes
        only one append block is needed, since the initial
        create only creates one append block.
        """

        metadata = None
        file_path = None
        fname = None
        save_dir = None
        cleaned_dir = False

        data_to_write = b""

        # obtain the file contents and meta information
        try:
            async for chunk in request_iterator:
                if metadata is None and chunk.metadata_json:
                    metadata = json.loads(chunk.metadata_json)
                    fname = metadata["filename"]
                    save_dir = os.path.join(self.node.local_dir, fname)

                    # Overwrite existing file by clearing old directory, if any
                    if not cleaned_dir:
                        try:
                            if os.path.exists(save_dir):
                                shutil.rmtree(save_dir, ignore_errors=True)
                        except Exception as e:
                            await aprint(f"Warning: failed to clear existing data for {fname}: {e}")
                        os.makedirs(save_dir, exist_ok=True)
                        cleaned_dir = True

                    # constructing the chunk name
                    first_entry = metadata["append_log"][0]
                    if isinstance(first_entry['client_vm'], list):
                        client_vm = "_".join(first_entry["client_vm"])
                    else:
                        client_vm = first_entry["client_vm"]
                    
                    # Sanitize client_vm which might be IP:PORT
                    client_vm = sanitize_filename(client_vm)
                    
                    counter = first_entry["counter"]
                    chunk_name = f"{client_vm}_{counter}_chunk"

                    # ensure directory for file path exists
                    file_path = os.path.join(save_dir, chunk_name)
                    os.makedirs(os.path.dirname(file_path), exist_ok=True)

                # start writing the content for this chunk
                if chunk.content:
                    data_to_write += chunk.content
        except Exception as e:
            await aprint(f"Error reading from request_iterator: {e}")
            import traceback
            await aprint(traceback.format_exc())
            raise

        if metadata is None or fname is None:
            raise ValueError("No metadata received in create request")
        
        if file_path is None:
            raise ValueError("File path not constructed")

        # save the file contents and metadata information using 1 lock (atomic)
        try:
            async with self.node.file_locks[fname]:
                # save the content (use "wb" for create, "ab" for append)
                async with aiofiles.open(file_path, "wb") as f:
                    await f.write(data_to_write)

                # save the metadata information
                meta_save_path = os.path.join(self.node.local_dir, fname, f"{fname}_metadata.json")
                async with aiofiles.open(meta_save_path, "w") as f:
                    for entry in metadata["append_log"]:
                        if isinstance(entry['client_vm'], list):
                            entry['client_vm'] = "_".join(entry['client_vm'])
                    await f.write(json.dumps(metadata))
        except Exception as e:
            await aprint(f"Error writing file {fname}: {e}")
            import traceback
            await aprint(traceback.format_exc())
            raise
        
        return metadata, file_path, fname

    async def replicate_create_file(self, request_iterator, context):
        """
        Called by the primary replica which sends metadata and file content to a replica
        upon a create. Replica saves the metadata and creates the initial chunk.
        """

        metadata, file_path, fname = await self.write_create_contents(request_iterator)

        # return acknowledgement back to the primary replica
        payload_to_return = {"Response": "ACK"}
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))
    
    async def create_file(self, request_iterator, context):
        """
        Called by the client receiving the create request and sent to the primary
        replica. Primary replica saves metadata information and file content. Passes
        this information along for storing at the other replicas. Implements ALL.
        """

        metadata, file_path, fname = await self.write_create_contents(request_iterator)

        # Sending to the other replicas so they can replicate the file
        other_replicas = metadata['replicas'][1:]
        for replica in other_replicas:
            replica_ip, replica_port = parse_node_id(replica)

            async def generate_file_stream(metadata, local_fname):
                async with self.node.file_locks[fname]:

                    # Send metadata first
                    yield dfs_pb2.DFSReplicateMsg(metadata_json=json.dumps(metadata))
                    
                    # Then send file data in chunks
                    async with aiofiles.open(local_fname, "rb") as f:
                        while True:
                            chunk = await f.read(1024 * 1024)
                            if not chunk:
                                break
                            yield dfs_pb2.DFSReplicateMsg(content=chunk)

            # Sending replica request
            try:
                async with grpc.aio.insecure_channel(f"{replica_ip}:{str(int(replica_port)+300)}") as channel:
                    dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                    result = await dfs_stub.replicate_create_file(generate_file_stream(metadata, file_path))
            except Exception as e:
                await aprint(f"create could not replica: {e}")

        payload_to_return = {"Response": "ACK"}
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

    async def append_file(self, request_iterator, context):
        """
        Called by the client receiving the append request and sent to the primary
        replica. Primary replica updates metadata information and file content
        saving the new append as a new chunk. Assumes append log contains
        a single entry representing the name of the new chunk.
        """

        metadata = None
        file_path = None
        fname = None

        data_to_write = b""

        # writes the file content into the local directory
        async for chunk in request_iterator:
            if metadata is None and chunk.metadata_json:
                metadata = json.loads(chunk.metadata_json)
                fname = metadata["filename"]

                # constructing the chunk name
                first_entry = metadata["append_log"][0]
                client_vm = "_".join(first_entry["client_vm"]) if isinstance(first_entry["client_vm"], list) else first_entry["client_vm"]
                client_vm = sanitize_filename(client_vm)
                
                counter = first_entry["counter"]
                chunk_name = f"{client_vm}_{counter}_chunk"

                # ensure directory for file path exists
                file_path = os.path.join(self.node.local_dir, fname, chunk_name)
                os.makedirs(os.path.dirname(file_path), exist_ok=True)

            # start writing the content for this chunk
            if chunk.content:
                data_to_write += chunk.content

        # write the file and update metadata together with 1 lock (atomic)
        async with self.node.file_locks[fname]:
            # write the file contents
            async with aiofiles.open(file_path, "ab") as f:
                await f.write(data_to_write)

            # update the metadata information
            meta_save_path = os.path.join(self.node.local_dir, fname, f"{fname}_metadata.json")
            async with aiofiles.open(meta_save_path, "r") as f:
                content = await f.read()
                data = json.loads(content)

            data["append_log"].append(metadata['append_log'][0])
            for entry in data["append_log"]:
                if isinstance(entry['client_vm'], list):
                    entry['client_vm'] = "_".join(entry['client_vm'])

            async with aiofiles.open(meta_save_path, "w") as f:
                await f.write(json.dumps(data))

        payload_to_return = {"Response": "ACK"}
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

    async def query_replicate(self, request, context):
        """
        Returns the Append Log for a given VM. If the file
        does not exist, returns the empty list.
        """

        received_metadata = json.loads(request.query)
        fname = received_metadata["filename"]

        # look through metadata.json and return the append log
        save_path = os.path.join(self.node.local_dir, fname)
        meta_path = f"{save_path}/{fname}_metadata.json"

        # if file does not exist, send back empty append log
        if not os.path.exists(meta_path):
            payload_to_return = {'append_log': []}
            return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

        async with self.node.file_locks[fname]:
            async with aiofiles.open(meta_path, "r") as f:
                content = await f.read()
                data = json.loads(content)

        my_appends = data['append_log']
        payload_to_return = {'append_log': data['append_log']}
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

    async def get_chunks(self, request, context):
        """
        Called by a replica to obtain missing append blocks
        it does not currently possess. These blocks are 
        sent in a stream back to the replica that requested it.
        """

        # obtain the missing chunk information
        received_metadata = json.loads(request.query)
        missing_chunks = received_metadata["missing_chunks"]
        fname = received_metadata["filename"]

        for missing_chunk in missing_chunks:

            # get these chunks from our local directory
            
            client_vm = missing_chunk['client_vm']
            if isinstance(client_vm, list): client_vm = "_".join(client_vm)
            client_vm = sanitize_filename(client_vm)
            
            fname_missing_chunk = f"{client_vm}_{missing_chunk['counter']}_chunk"
            fname_missing_chunk_path = os.path.join(self.node.local_dir, fname, fname_missing_chunk)

            # first send the missing append block name
            yield dfs_pb2.DFSCreateMsg(metadata_json=json.dumps({"chunk_name": fname_missing_chunk}))

            # send over the missing append block
            async with self.node.file_locks[fname]:
                async with aiofiles.open(fname_missing_chunk_path, "rb") as f:
                    while True:
                        chunk = await f.read(1024 * 1024)
                        if not chunk:
                            break
                        yield dfs_pb2.DFSCreateMsg(content=chunk)

    async def send_chunks(self, request_iterator, context):
        """
        Called by the primary replica which sends 
        the chunks to the replica. Handles the case
        where the replica that is being sent these chunks
        does not have that file yet.
        """

        # to be filled in by the metadata
        received_metadata = None
        fname = None
        chunks = {}
        replicas = None
        missing_in_replica = []

        async for msg in request_iterator:
            # fill in the metadata
            if received_metadata is None:
                received_metadata = json.loads(msg.metadata_json)
                fname = received_metadata["filename"]
                missing_in_replica = received_metadata.get("missing_in_replica", [])
                replicas = received_metadata["replicas"]
                # ensure directory exists
                save_path = os.path.join(self.node.local_dir, fname)
                os.makedirs(save_path, exist_ok=True)
                continue
            
            # next message is the append chunk name, add contents to the chunks dictionary
            if msg.metadata_json and received_metadata is not None:
                header = json.loads(msg.metadata_json)
                current_chunk_name = header["chunk_name"]
                file_path = os.path.join(self.node.local_dir, fname, current_chunk_name)
                
                # adding the file_path to the chunks
                if file_path not in chunks:
                    chunks[file_path] = b""

                continue
            
            # we write the file content to the append block (stored in dict for now)
            if msg.content:
                chunks[file_path] += msg.content
        
        # update metadata, create if it does not exist yet
        meta_path = os.path.join(save_path, f"{fname}_metadata.json")

        # write the file and update metadata together with 1 lock (atomic)
        async with self.node.file_locks[fname]:
            # check if meta exsists, if not create, otherwise update
            if os.path.exists(meta_path):
                async with aiofiles.open(meta_path, "r") as f:
                    content = await f.read()
                    data = json.loads(content)
            else:
                data = {"filename": fname, "replicas": replicas, "append_log": []}

            # adding missing entries to the append log
            for missing_entry in missing_in_replica:
                if missing_entry not in data["append_log"]:
                    data["append_log"].append(missing_entry)

            # write the new update metadata
            async with aiofiles.open(meta_path, "w") as f:
                await f.write(json.dumps(data))

            # write the contents of the chunk
            for file_path in chunks.keys():
                async with aiofiles.open(file_path, "ab") as f:
                    await f.write(chunks[file_path])

        payload_to_return = {"Status": "Success!"}
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))
    
    async def multi_append(self, request, context):

        await aprint("Launching multi_append!")

        # parsing the received input
        received_metadata = json.loads(request.query)
        fname_to_append = received_metadata["hydfs_file"]
        local_file = received_metadata["local_file"]

        alive_nodes = {k: v for k, v in self.node.fd.membership_list.items() if v.get('status') in ('ALIVE', 'SUSPECTED', 'alive', 'suspect')}
        successor_nodes = find_successor(alive_nodes, fname_to_append, min(self.node.num_replicas, len(alive_nodes) -1))

        succ_ip, succ_port = parse_node_id(successor_nodes[0])

        local_file_dir = os.path.join(self.node.local_dir, local_file)

        if not os.path.exists(local_file):
            await aprint(f"FAILED: File Not Found '{local_file}'. Cannot append.")
        else:
            # metadata to be sent to primary replica as part of the append
            metadata = {
                "filename": fname_to_append,
                "append_log": []
            }

            metadata["append_log"].append({
                "client_vm": self.node.node_id.split("_")[:-1],
                "counter": self.node.local_counter
            })

            self.node.local_counter += 1

            async def generate_file_stream(metadata, local_file):
                """Streams the contents of the metadata and file"""
                # Send metadata first
                yield dfs_pb2.DFSAppendMsg(metadata_json=json.dumps(metadata))

                # Then send file data in chunks (no lock needed, local file)
                async with aiofiles.open(local_file, "rb") as f:
                    while True:
                        chunk = await f.read(1024 * 1024)
                        if not chunk:
                            break
                        yield dfs_pb2.DFSAppendMsg(content=chunk)

            # send all of these contents to the primary replica
            async with grpc.aio.insecure_channel(f"{succ_ip}:{str(int(succ_port)+300)}") as channel:
                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                stream = generate_file_stream(metadata, local_file)
                result = await dfs_stub.append_file(stream)
                await aprint(f"Append initiated succesfully!")

            payload_to_return = {'Result': True}
            return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

    async def merge_file(self, request, context):
        """
        Merge process intitiated by the primary replcia.
        First makes sure the primary replica is up to date
        with other replicas. Then makes sure all the replicas
        are up to date with the replica.
        """
        
        received_metadata = json.loads(request.query)
        fname = received_metadata["filename"]

        # construct save path
        save_path = os.path.join(self.node.local_dir, fname)

        # load metadata
        async with self.node.file_locks[fname]:
            async with aiofiles.open(f"{save_path}/{fname}_metadata.json", "r") as f:
                content = await f.read()
                data = json.loads(content)

        # obtaining the primary appends
        primary_appends = data['append_log']

        for entry in primary_appends:
            if isinstance(entry['client_vm'], list):
                entry['client_vm'] = "_".join(entry['client_vm'])

        # making sure the primary replica is up to speed w/ other replicas
        replicas = data['replicas'][1:]

        for replica in replicas:
            # re-load the data and primary appends again
            async with self.node.file_locks[fname]:
                save_path = os.path.join(self.node.local_dir, fname)
                async with aiofiles.open(f"{save_path}/{fname}_metadata.json", "r") as f:
                    content = await f.read()
                    data = json.loads(content)
            primary_appends = data['append_log']
            for entry in primary_appends:
                if isinstance(entry['client_vm'], list):
                    entry['client_vm'] = "_".join(entry['client_vm'])

            # ask replica for the file status with an rpc
            replica_ip, replica_port = parse_node_id(replica)

            # ask for the append log from the replica
            async with grpc.aio.insecure_channel(f"{replica_ip}:{str(int(replica_port)+300)}") as channel:
                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                resp = await dfs_stub.query_replicate(dfs_pb2.DFSQueryMsg(query=json.dumps({"filename": fname})))
            replica_payload = json.loads(resp.response)
            replica_appends = replica_payload['append_log']   
            
            # cleaning up the append logs
            for entry in replica_appends:
                if isinstance(entry['client_vm'], list):
                    entry['client_vm'] = "_".join(entry['client_vm'])
            
            # compute what is missing in primary
            _, missing_in_primary = compare_appends(primary_appends, replica_appends)

            # make a connection to replica server to get chunks
            if len(missing_in_primary) > 0:
                async with grpc.aio.insecure_channel(f"{replica_ip}:{str(int(replica_port)+300)}") as channel:
                    # obtain missing chunks from replicas
                    dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                    data_to_send = {"filename": fname, "missing_chunks": missing_in_primary}

                    chunks_received = {}
                    curr_chunk_name = None
                    response_stream = dfs_stub.get_chunks(dfs_pb2.DFSQueryMsg(query=json.dumps(data_to_send)))

                    # get the streamed file contents
                    async for arrived_chunk in response_stream:
                        if arrived_chunk.metadata_json:
                            meta_info = json.loads(arrived_chunk.metadata_json)
                            curr_chunk_name = meta_info["chunk_name"]
                            chunks_received[curr_chunk_name] = b""
                        elif arrived_chunk.content:
                            if curr_chunk_name is not None:
                                chunks_received[curr_chunk_name] += arrived_chunk.content

                    # saving the missing chunks, hold the lock to update both metadata and write file chunks (atomic)
                    async with self.node.file_locks[fname]:
                        for chunk_name, chunk_data in chunks_received.items():
                            chunk_path = os.path.join(save_path, chunk_name)
                            async with aiofiles.open(chunk_path, "wb") as f:
                                await f.write(chunk_data)

                        # load metadata and update with the new appends
                        save_path = os.path.join(self.node.local_dir, fname)
                        async with aiofiles.open(f"{save_path}/{fname}_metadata.json", "r") as f:
                            content = await f.read()
                            data = json.loads(content)
                        for missing_entry in missing_in_primary:
                            if missing_entry not in data["append_log"]:
                                data['append_log'].append(missing_entry)
                        
                        # save updated metadata information
                        async with aiofiles.open(f"{save_path}/{fname}_metadata.json", "w") as f:
                            await f.write(json.dumps(data))

        # load the new metadata with updates (if any)
        async with self.node.file_locks[fname]:
            async with aiofiles.open(f"{save_path}/{fname}_metadata.json", "r") as f:
                content = await f.read()
                data = json.loads(content)

        # obtaining the primary appends
        primary_appends = data['append_log']
        for entry in primary_appends:
            if isinstance(entry['client_vm'], list):
                entry['client_vm'] = "_".join(entry['client_vm'])

        # ensuring that the other replicas are identical
        for replica in replicas:
            # ask replica for the file status with an rpc
            replica_ip, replica_port = parse_node_id(replica)

            # ask for the append log from the replica
            async with grpc.aio.insecure_channel(f"{replica_ip}:{str(int(replica_port)+300)}") as channel:
                dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                resp = await dfs_stub.query_replicate(dfs_pb2.DFSQueryMsg(query=json.dumps({"filename": fname})))
            replica_payload = json.loads(resp.response)

            # obtaining the replica appends
            replica_appends = replica_payload['append_log'] 
            for entry in replica_appends:
                if isinstance(entry['client_vm'], list):
                    entry['client_vm'] = "_".join(entry['client_vm'])

            missing_in_replica, _ = compare_appends(primary_appends, replica_appends)

            if len(missing_in_replica) > 0:
                # make a conenction replica server to send missing chunks
                async with grpc.aio.insecure_channel(f"{replica_ip}:{str(int(replica_port)+300)}") as channel:
                    payload_to_send = {
                        "filename": fname,
                        "replicas": data["replicas"],
                        "missing_in_replica": missing_in_replica,
                        "chunks": {}  # all actual chunk data stored here
                    }

                    # Sending missing chunks to replicas
                    for missing_chunk in missing_in_replica:
                        client_vm = missing_chunk['client_vm']
                        if isinstance(client_vm, list): client_vm = "_".join(client_vm)
                        client_vm = sanitize_filename(client_vm)
                        
                        chunk_name = f"{client_vm}_{missing_chunk['counter']}_chunk"
                        chunk_path = os.path.join(self.node.local_dir, fname, chunk_name)
                        payload_to_send["chunks"][chunk_name] = chunk_path  

                    async def generate_chunks_stream(payload):
                        # Send metadata first
                        meta_payload = payload.copy()
                        meta_payload["chunks"] = {}
                        yield dfs_pb2.DFSReplicateMsg(metadata_json=json.dumps(meta_payload))

                        for chunk_name, chunk_path in payload["chunks"].items():
                            await aprint(f"Sending over {chunk_name} to the replica")
                            # next yield the append chunk name
                            chunk_header = {"chunk_name": chunk_name}
                            yield dfs_pb2.DFSReplicateMsg(metadata_json=json.dumps(chunk_header))

                            # stream the file contents in 1 MB blocks
                            async with self.node.file_locks[fname]:
                                async with aiofiles.open(chunk_path, "rb") as f:
                                    while True:
                                        chunk = await f.read(1024 * 1024)
                                        if not chunk:
                                            break
                                        self.node.start_bandwidth += len(chunk)
                                        yield dfs_pb2.DFSReplicateMsg(content=chunk)

                    dfs_stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                    stream = generate_chunks_stream(payload_to_send)
                    resp = await dfs_stub.send_chunks(stream)

        payload_to_return = {"Response": "ACK"}
        return dfs_pb2.DFSResponseMsg(response=json.dumps(payload_to_return))

    async def get_file(self, request, context):
        """
        Returns a stream that gets a file sorted by counter to preserve append order.
        """
        received_metadata = json.loads(request.query)
        fname_to_get = received_metadata["filename"]

        # Check if the file exists
        local_file_dir = os.path.join(self.node.local_dir, fname_to_get)
        tomb_path = os.path.join(local_file_dir, "tombstone")

        if not os.path.exists(local_file_dir):
            await aprint(f"Error: File {fname_to_get} does not exist in storage")
            await aprint(f"  Expected directory: {local_file_dir}")
            yield dfs_pb2.DFSCreateMsg()
            return
            
        if os.path.exists(tomb_path):
            await aprint(f"Error: File {fname_to_get} is marked as deleted (tombstone exists)")
            yield dfs_pb2.DFSCreateMsg()
            return
        
        # Get sorted chunk files
        try:
            sorted_files = list_sorted_chunks(local_file_dir)
        except Exception as e:
            await aprint(f"Error sorting chunks for {fname_to_get}: {e}")
            import traceback
            await aprint(traceback.format_exc())
            sorted_files = []
        
        if not sorted_files:
            # Directory exists but no chunks - log and return empty stream
            await aprint(f"Warning: File {fname_to_get} directory exists but contains no chunk files")
            await aprint(f"  Directory: {local_file_dir}")
            if os.path.exists(local_file_dir):
                dir_contents = os.listdir(local_file_dir)
                await aprint(f"  Contents: {dir_contents}")
            yield dfs_pb2.DFSCreateMsg()
            return
        
        # Stream chunks in order
        async with self.node.file_locks[fname_to_get]:
            for file in sorted_files:
                chunk_path = os.path.join(self.node.local_dir, fname_to_get, file)
                if not os.path.exists(chunk_path):
                    continue
                try:
                    async with aiofiles.open(chunk_path, "rb") as f:
                        while True:
                            chunk = await f.read(1024 * 1024)
                            if not chunk:
                                break
                            yield dfs_pb2.DFSCreateMsg(content=chunk)
                except Exception as e:
                    await aprint(f"Error reading chunk {file}: {e}")
                    continue
                            
