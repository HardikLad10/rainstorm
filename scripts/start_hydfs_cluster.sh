#!/bin/bash
# Start HyDFS cluster on all VMs

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

LEADER="fa25-cs425-8901.cs.illinois.edu"
# Use -u for unbuffered output so logs appear immediately
PYTHON="python3.12 -u"

echo "========================================"
echo "  Starting HyDFS Cluster"
echo "========================================"

# Kill any existing processes first
echo "Cleaning up old processes..."
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$VM" \
        "pkill -9 -f hydfs_service.py 2>/dev/null" &
done
wait
sleep 2

# Start Leader first
echo "Starting Leader ($LEADER)..."
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$LEADER" \
    "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $LEADER >hydfs.log 2>&1 &"
echo "✓ Leader command sent"
sleep 3

# Start all workers
echo "Starting Workers..."
for i in 02 03 04 05 06 07 08 09 10; do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    echo "  Starting $VM..."
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$VM" \
        "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $VM >hydfs.log 2>&1 &"
done
echo "All start commands sent."

echo ""
echo "========================================"
echo "  Verifying HyDFS Cluster..."
echo "========================================"
sleep 5

RUNNING=0
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    STATUS=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$VM" \
        "pgrep -f 'python3.12.*hydfs_service' >/dev/null && echo 'Running' || echo 'NOT running'" 2>/dev/null)
    if [ "$STATUS" = "Running" ]; then
        echo "✓ $VM - Running"
        ((RUNNING++))
    else
        echo "✗ $VM - NOT running"
    fi
done

echo ""
echo "========================================"
echo "  $RUNNING / $SERVER_COUNT nodes running"
echo "========================================"

