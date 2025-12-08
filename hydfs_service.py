
import sys
import os
import argparse
import threading
import asyncio
import time

# Add MP2 and MP3 to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP2'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'MP3'))

import membership
import hydfs_server

def run_service():
    parser = argparse.ArgumentParser(description="HyDFS Service")
    parser.add_argument("--port", type=int, required=True, help="MP2 UDP Port (default recomendation: 5000)")
    parser.add_argument("--introducer", type=str, required=True, help="Introducer IP:Port")
    parser.add_argument("--ip", type=str, required=True, help="This Machine's IP")
    
    args = parser.parse_args()

    print(f"Starting HyDFS Node on {args.ip}:{args.port}")

    # Initialize MP2 Daemon
    # Control port will be args.port + 2 (similar to RainStorm convention, but consistent for HyDFS)
    control_port = args.port + 2
    
    member_daemon = membership.Daemon(
        hostname=args.ip,
        introducer=args.introducer,
        port=args.port,
        mode='gossip',
        drop=0.0,
        t_fail=999999.0,   # Effectively disable failure detection
        t_cleanup=999999.0,
        t_suspect=999999.0,
        heartbeat_interval=1,
        control_port=control_port
    )
    
    if member_daemon.id != member_daemon.introducer:
         threading.Thread(target=member_daemon.join_loop, daemon=True).start()

    threading.Thread(target=member_daemon.receiver, daemon=True).start()
    threading.Thread(target=member_daemon.gossip, daemon=True).start()
    # DISABLED: threading.Thread(target=member_daemon.failure_checker, daemon=True).start()
    threading.Thread(target=member_daemon.control_server, daemon=True).start()
    
    # Start HyDFS Server
    hydfs_server.run_hydfs_server(member_daemon, args.ip, args.port)

if __name__ == "__main__":
    run_service()
