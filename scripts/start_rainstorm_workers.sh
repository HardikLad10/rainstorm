#!/bin/bash
# Start RainStorm workers on VMs 2-10
# Run this from your local terminal AFTER starting the Leader on VM1

echo "=========================================="
echo "  Starting RainStorm Workers (VMs 2-10)"
echo "=========================================="

# VM IPs array (index matches VM number)
declare -A VM_IPS
VM_IPS[2]="172.22.95.225"
VM_IPS[3]="172.22.155.40"
VM_IPS[4]="172.22.159.40"
VM_IPS[5]="172.22.95.226"
VM_IPS[6]="172.22.155.41"
VM_IPS[7]="172.22.159.41"
VM_IPS[8]="172.22.95.227"
VM_IPS[9]="172.22.155.42"
VM_IPS[10]="172.22.159.42"

INTRODUCER="172.22.159.39:6000"
PORT=6000
HYDFS_PORT=5000

# Start workers on VMs 2-10
for i in {2..10}; do
    IP=${VM_IPS[$i]}
    echo "Starting worker on VM$i ($IP)..."
    ssh VM$i "cd ~/mp4_8 && python3.12 rainstorm.py --port $PORT --introducer $INTRODUCER --ip $IP --hydfs_mp2_port $HYDFS_PORT" &
done

echo ""
echo "=========================================="
echo "  All workers starting in background"
echo "=========================================="
echo ""
echo "Workers will connect to Leader at $INTRODUCER"
echo ""
echo "Once workers join, type 'start' in the Leader console."
echo ""
echo "To stop all workers, run:"
echo "  for i in {1..10}; do ssh VM\$i \"pkill -9 -f 'python3.12 rainstorm'\" 2>/dev/null; done"
echo ""

# Wait for all background jobs
wait

echo "All workers have exited."
