
import sys
import os
import time
import argparse
import threading

# Setup paths
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP2'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))

import hydfs_client

class HyDFSTool:
    def __init__(self, hydfs_mp2_port):
        # We don't need our own membership anymore.
        # We act as a client connecting to the local HyDFS service.
        self.client = hydfs_client.HyDFSClient("tool", hydfs_mp2_port=hydfs_mp2_port)
        
    def run(self, action, local_file, hydfs_file):
        print("Waiting for connection to HyDFS Agent...")
        
        # Try to fetch membership immediately (don't wait for background thread)
        success = False
        for attempt in range(10):  # Try 10 times with 0.5s intervals = 5 seconds
            if self.client._fetch_membership_once():
                if self.client.membership_list:
                    success = True
                    break
            time.sleep(0.5)
        
        # Also wait for background updater if first attempt failed
        if not success:
            for i in range(20):  # 10 seconds total
                if self.client.membership_list:
                    success = True
                    break
                time.sleep(0.5)
            
        if not success or not self.client.membership_list:
            print("Error: Could not connect to HyDFS Agent (or Agent has no peers). Is hydfs_service.py running?")
            print(f"Tried to connect to control port {self.client.mp2_control_port}")
            print("Debug: Try running 'echo LIST_MEM | nc localhost 5002' to verify HyDFS is running")
            print(f"Current membership_list length: {len(self.client.membership_list)}")
            if len(self.client.membership_list) == 0:
                print("  -> Membership list is empty. Check if hydfs_service.py is running on this VM.")
            return

        print(f"Connected. Membership size: {len(self.client.membership_list)}")
        
        if action == "put":
            print(f"Uploading {local_file} to {hydfs_file}...")
            try:
                if self.client.create(local_file, hydfs_file):
                    print("Upload Successful!")
                else:
                    print("Upload Failed.")
            except Exception as e:
                print(f"Upload Failed: {e}")
        elif action == "get":
            print(f"Downloading {hydfs_file} to {local_file}...")
            try:
                if self.client.get(hydfs_file, local_file):
                    print("Download Successful!")
                else:
                    print("Download Failed.")
            except Exception as e:
                print(f"Download Failed: {e}")
        elif action == "append":
            print(f"Appending {local_file} to {hydfs_file}...")
            try:
                if self.client.append(hydfs_file, local_file=local_file):
                     print("Append Successful!")
                else:
                     print("Append Failed.")
            except Exception as e:
                print(f"Append Failed: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hydfs_mp2_port", type=int, default=5000, help="Local HyDFS MP2 Port")
    parser.add_argument("action", choices=["put", "get", "append"])
    parser.add_argument("file1", help="For put/append: local_file, For get: hydfs_file")
    parser.add_argument("file2", help="For put/append: hydfs_file, For get: local_file")
    
    args = parser.parse_args()
    
    tool = HyDFSTool(args.hydfs_mp2_port)
    
    # Swap arguments for "get" action
    if args.action == "get":
        # get hydfs_file local_file
        tool.run(args.action, args.file2, args.file1)  # local_file, hydfs_file
    else:
        # put/append local_file hydfs_file
        tool.run(args.action, args.file1, args.file2)  # local_file, hydfs_file
    
    time.sleep(1)
    sys.exit(0)
