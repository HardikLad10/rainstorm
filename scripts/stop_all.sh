#!/bin/bash
# Stop all RainStorm and HyDFS processes on all VMs

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

echo "========================================"
echo "  Stopping All Processes"
echo "========================================"

for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    echo "Stopping processes on $VM..."
    ssh -o StrictHostKeyChecking=no "$SSH_USERNAME@$VM" "pkill -f rainstorm.py 2>/dev/null; pkill -f hydfs_service.py 2>/dev/null; pkill -f task_manager.py 2>/dev/null"
    echo "✓ $VM"
done

echo ""
echo "All processes stopped!"

