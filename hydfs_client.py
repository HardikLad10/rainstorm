
import sys
import os
import json
import socket
import threading
import time
import queue
import hashlib
from collections import defaultdict

try:
    import grpc
except ImportError:
    grpc = None

# Add MP3 and MP2 path
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP2'))

try:
    import dfs_pb2
    import dfs_pb2_grpc
    import utils
except ImportError:
    # Fail gracefully if paths are wrong (but they should be right in execution)
    if 'utils' not in locals(): utils = None
    pass


class HyDFSClient:
    def __init__(self, client_id, hydfs_mp2_port=5000):
        self.client_id = client_id
        self.membership_list = [] # List of node_ids
        self.counter = 0
        self.dfs_port_offset = 300
        self.num_replicas = 2 
        self.hydfs_mp2_port = hydfs_mp2_port
        self.mp2_control_port = hydfs_mp2_port + 2 # Convention: MP2 Port + 2
        
        # Start background membership updater
        threading.Thread(target=self.membership_updater, daemon=True).start()
        # Try once immediately (don't wait for first sleep)
        self._fetch_membership_once()

    def _fetch_membership_once(self):
        """Fetch membership once (called immediately on startup)"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect(('127.0.0.1', self.mp2_control_port))
            sock.sendall(b"LIST_MEM\n")
            
            response = b""
            sock.settimeout(3.0)
            while True:
                try:
                    chunk = sock.recv(4096)
                    if not chunk: break
                    response += chunk
                except socket.timeout:
                    break
            sock.close()
            
            # Parse response
            # Format: "Member fa25-cs425-8901.cs.illinois.edu:5000: status=alive, incarnation=59256"
            members = []
            response_str = response.decode('utf-8', errors='ignore')
            lines = response_str.split('\n')
            
            for line in lines:
                line = line.strip()
                if not line or not line.startswith("Member "):
                    continue
                
                # Parse: "Member fa25-cs425-8901.cs.illinois.edu:5000: status=alive, incarnation=59256"
                # Extract member ID (between "Member " and ": status")
                if ": status=" in line:
                    member_id = line.split("Member ")[1].split(": status=")[0]
                    # Extract status
                    if "status=" in line and "," in line:
                        status_part = line.split("status=")[1].split(",")[0].strip()
                        if status_part.lower() == 'alive':
                            members.append(member_id)
            
            if members:
                self.update_membership(members)
                return True  # Success
            return False  # No members found
        except socket.timeout:
            return False
        except ConnectionRefusedError:
            return False
        except Exception as e:
            # Debug: uncomment to see errors
            # print(f"[HyDFSClient] _fetch_membership_once error: {e}")
            return False

    def membership_updater(self):
        while True:
            try:
                # Query local HyDFS agent for membership
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(2.0)  # Add timeout
                sock.connect(('127.0.0.1', self.mp2_control_port))
                sock.sendall(b"LIST_MEM\n")
                
                response = b""
                sock.settimeout(2.0)
                while True:
                    try:
                        chunk = sock.recv(4096)
                        if not chunk: break
                        response += chunk
                    except socket.timeout:
                        break
                sock.close()
                
                # Parse response
                # Format: "Member fa25-cs425-8901.cs.illinois.edu:5000: status=alive, incarnation=59256"
                members = []
                response_str = response.decode('utf-8', errors='ignore')
                lines = response_str.split('\n')
                
                for line in lines:
                    line = line.strip()
                    if not line or not line.startswith("Member "):
                        continue
                    
                    # Parse: "Member fa25-cs425-8901.cs.illinois.edu:5000: status=alive, incarnation=59256"
                    if ": status=" in line:
                        member_id = line.split("Member ")[1].split(": status=")[0]
                        # Extract status
                        if "status=" in line and "," in line:
                            status_part = line.split("status=")[1].split(",")[0].strip()
                            if status_part.lower() == 'alive':
                                members.append(member_id)
                
                if members:
                    self.update_membership(members)
                
            except Exception as e:
                # print(f"[HyDFSClient] Failed to fetch membership from 127.0.0.1:{self.mp2_control_port}: {e}")
                pass
            
            time.sleep(2)

    def update_membership(self, members):
        """
        Update the list of alive members (node_ids).
        Members should be a list of strings: ["IP_PORT_TIMESTAMP", ...]
        """
        self.membership_list = members

    def create(self, local_file, hydfs_file):
        if not self.membership_list:
            print("Error: No membership list available")
            return False
            
        # Verify local file exists
        if not os.path.exists(local_file):
            print(f"Error: Local file does not exist: {local_file}")
            return False
        
        file_size = os.path.getsize(local_file)
        print(f"Uploading {local_file} ({file_size} bytes) to HyDFS as {hydfs_file}...")
            
        successors = utils.find_successor(self.membership_list, hydfs_file, self.num_replicas)
        if not successors:
            print(f"Error: Could not find replicas for {hydfs_file}")
            return False
        
        print(f"Primary replica: {successors[0]}, All replicas: {successors}")
            
        primary = successors[0]
        # Primary format usually IP:PORT-TIMESTAMP
        primary_ip = primary.split(':')[0]
        primary_port = primary.split(':')[1].split('-')[0]
        grpc_port = int(primary_port) + self.dfs_port_offset
        
        metadata = {
            "filename": hydfs_file,
            "replicas": successors,
            "append_log": [{
                "client_vm": self.client_id,
                "counter": self.counter
            }]
        }
        self.counter += 1
        
        bytes_sent = 0
        def request_iterator():
            nonlocal bytes_sent
            yield dfs_pb2.DFSCreateMsg(metadata_json=json.dumps(metadata))
            if os.path.exists(local_file):
                with open(local_file, 'rb') as f:
                    while True:
                        chunk = f.read(1024 * 1024)
                        if not chunk:
                            break
                        bytes_sent += len(chunk)
                        yield dfs_pb2.DFSCreateMsg(content=chunk)
            else:
                print(f"Error: Local file disappeared: {local_file}")
                
        try:
            print(f"Connecting to primary replica at {primary_ip}:{grpc_port}...")
            channel = grpc.insecure_channel(f"{primary_ip}:{grpc_port}")
            stub = dfs_pb2_grpc.DFSHandlerStub(channel)
            response = stub.create_file(request_iterator())
            
            # Verify response
            if response and response.response:
                response_data = json.loads(response.response)
                if response_data.get("Response") == "ACK":
                    print(f"Upload successful! Sent {bytes_sent} bytes to primary replica.")
                    return True
                else:
                    print(f"Upload failed: Unexpected response: {response_data}")
                    return False
            else:
                print(f"Upload failed: No response from server")
                return False
        except grpc.RpcError as e:
            print(f"HyDFS Create failed (gRPC error): {e.code()} - {e.details()}")
            return False
        except Exception as e:
            print(f"HyDFS Create failed: {e}")
            import traceback
            traceback.print_exc()
            return False

    def append(self, hydfs_file, local_file=None, content_bytes=None):
        # Local fallback if grpc missing
        if not grpc or not utils:
             with open(hydfs_file, 'ab') as f: # Append mode
                 if local_file:
                     with open(local_file, 'rb') as lf:
                          f.write(lf.read())
                 elif content_bytes:
                     f.write(content_bytes)
             return True

        if not self.membership_list:
            # print("No membership list available")
            return False
            
        successors = utils.find_successor(self.membership_list, hydfs_file, self.num_replicas)
        if not successors: return False

        primary = successors[0]
        primary_ip = primary.split(':')[0]
        primary_port = primary.split(':')[1].split('-')[0]
        
        metadata = {
            "filename": hydfs_file,
            "append_log": [{
                "client_vm": self.client_id,
                "counter": self.counter
            }]
        }
        self.counter += 1
        
        def request_iterator():
            yield dfs_pb2.DFSAppendMsg(metadata_json=json.dumps(metadata))
            if local_file:
                with open(local_file, 'rb') as f:
                    while True:
                        chunk = f.read(1024 * 1024)
                        if not chunk:
                            break
                        yield dfs_pb2.DFSAppendMsg(content=chunk)
            elif content_bytes:
                 yield dfs_pb2.DFSAppendMsg(content=content_bytes)
                 
        try:
            channel = grpc.insecure_channel(f"{primary_ip}:{int(primary_port) + self.dfs_port_offset}")
            stub = dfs_pb2_grpc.DFSHandlerStub(channel)
            stub.append_file(request_iterator())
            return True
        except Exception as e:
            print(f"HyDFS Append failed: {e}")
            return False

    def get(self, hydfs_file, local_file):
        # Local fallback if grpc missing
        if not grpc or not utils:
             if os.path.exists(hydfs_file):
                 with open(hydfs_file, 'rb') as f:
                     with open(local_file, 'wb') as lf:
                         lf.write(f.read())
                 return True
             return False

        if not self.membership_list:
             print("Error: No membership list available")
             return False

        successors = utils.find_successor(self.membership_list, hydfs_file, self.num_replicas)
        if not successors:
            print(f"Error: Could not find replicas for {hydfs_file}")
            return False

        metadata = json.dumps({"filename": hydfs_file})
        
        bytes_written = 0
        last_error = None
        for replica in successors:
            ip = replica.split(':')[0]
            port = replica.split(':')[1].split('-')[0]
            grpc_port = int(port) + self.dfs_port_offset
            try:
                channel = grpc.insecure_channel(f"{ip}:{grpc_port}")
                stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                response_stream = stub.get_file(dfs_pb2.DFSQueryMsg(query=metadata))
                
                with open(local_file, 'wb') as f:
                    chunk_count = 0
                    for chunk in response_stream:
                        if chunk.content:
                            f.write(chunk.content)
                            bytes_written += len(chunk.content)
                            chunk_count += 1
                
                if bytes_written > 0:
                    print(f"Downloaded {bytes_written} bytes from replica {replica}")
                    return True
                else:
                    print(f"Warning: File {hydfs_file} returned empty stream from replica {replica} (gRPC port {grpc_port})")
                    last_error = f"Empty stream from {replica}"
                    continue
            except grpc.RpcError as e:
                error_msg = f"gRPC error from {replica} (port {grpc_port}): {e.code()} - {e.details()}"
                print(error_msg)
                last_error = error_msg
                continue
            except Exception as e:
                error_msg = f"Failed to get from {replica} (port {grpc_port}): {e}"
                print(error_msg)
                last_error = error_msg
                continue
        
        # If we get here, all replicas failed
        if os.path.exists(local_file):
            os.remove(local_file)  # Remove empty file
        print(f"Error: Could not download {hydfs_file} from any replica. Last error: {last_error}")
        return False
        
    def get_to_memory(self, hydfs_file):
        """
        Reads file from HyDFS and returns bytes.
        """
        if not grpc or not utils:
            if os.path.exists(hydfs_file):
                 with open(hydfs_file, 'rb') as f:
                     return f.read()
            return None

        if not self.membership_list: return None

        successors = utils.find_successor(self.membership_list, hydfs_file, self.num_replicas)

        metadata = json.dumps({"filename": hydfs_file})
        
        data = b''
        for replica in successors:
            ip = replica.split(':')[0]
            port = replica.split(':')[1].split('-')[0]
            try:
                channel = grpc.insecure_channel(f"{ip}:{int(port) + self.dfs_port_offset}")
                stub = dfs_pb2_grpc.DFSHandlerStub(channel)
                response_stream = stub.get_file(dfs_pb2.DFSQueryMsg(query=metadata))
                
                for chunk in response_stream:
                    if chunk.content:
                        data += chunk.content
                return data
            except Exception as e:
                # print(f"Failed to get from {replica}: {e}")
                continue
        return None

