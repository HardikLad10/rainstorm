
import sys
import os
import time
import argparse
import threading
from collections import defaultdict

# Setup paths
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP2'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))

import membership
import hydfs_client
from MP3.utils import hash_key

class FileUploader:
    def __init__(self, ip, port, introducer, local_file, hydfs_file):
        self.ip = ip
        self.port = port
        self.node_id = f"{ip}:{port}"
        
        # Start MP2 to get membership
        self.membership = membership.Daemon(
            hostname=ip,
            introducer=introducer,
            port=port,
            mode='gossip', # or pingack
            drop=0,
            t_fail=2,
            t_cleanup=2,
            t_suspect=1.8,
            heartbeat_interval=0.5
        )
        # Start MP2 threads
        threading.Thread(target=self.membership.join_loop, daemon=True).start()
        threading.Thread(target=self.membership.receiver, daemon=True).start()
        threading.Thread(target=self.membership.pingack_loop, daemon=True).start()
        threading.Thread(target=self.membership.gossip, daemon=True).start()
        threading.Thread(target=self.membership.failure_checker, daemon=True).start()
        
        self.local_file = local_file
        self.hydfs_file = hydfs_file
        self.client = hydfs_client.HyDFSClient(self.membership, self.node_id)
        
    def run(self):
        print(f"Joining cluster via {self.membership.introducer}...")
        # Wait for membership to stabilize
        time.sleep(5) 
        
        print(f"Membership size: {len(self.membership.members)}")
        if len(self.membership.members) < 2:
            print("Warning: Cluster seems small. Ensure other nodes are running.")
            
        print(f"Uploading {self.local_file} to HyDFS as {self.hydfs_file}...")
        try:
            self.client.create(self.local_file, self.hydfs_file)
            print("Upload Successful!")
        except Exception as e:
            print(f"Upload Failed: {e}")
            
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ip", required=True, help="Local IP")
    parser.add_argument("--port", type=int, default=5100, help="Local Port (must be distinct from RainStorm if running on same machine, but ideally run on Leader machine before Leader starts or on another machine)")
    parser.add_argument("--introducer", required=True)
    parser.add_argument("local_file")
    parser.add_argument("hydfs_file")
    
    args = parser.parse_args()
    
    uploader = FileUploader(args.ip, args.port, args.introducer, args.local_file, args.hydfs_file)
    uploader.run()
    # Keep alive briefly then exit?
    time.sleep(2)
    sys.exit(0)
