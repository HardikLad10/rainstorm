#!/bin/bash
# Start HyDFS Workers (VMs 2-10) - assumes leader is already running

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

LEADER="fa25-cs425-8901.cs.illinois.edu"
PYTHON="python3.12 -u"

echo "=========================================="
echo "  Starting HyDFS Workers"
echo "=========================================="
echo "Leader: $LEADER"
echo ""

# Clean up any existing worker processes first
echo "[1/3] Cleaning up old worker processes..."
for i in 02 03 04 05 06 07 08 09 10; do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "pkill -9 -f hydfs_service.py 2>/dev/null; pkill -9 -f python3.12.*hydfs_service 2>/dev/null" &
done
wait
sleep 2
echo "✓ Cleanup complete"
echo ""

# Start all workers
echo "[2/3] Starting workers..."
for i in 02 03 04 05 06 07 08 09 10; do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    echo "  Starting $VM..."
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $VM >hydfs.log 2>&1 &"
done
echo "✓ All worker start commands sent"
echo ""

# Wait for nodes to join
echo "[3/3] Waiting for workers to join cluster..."
echo "  (This takes 10-20 seconds)"
sleep 15

# Verify membership
echo ""
echo "=========================================="
echo "  Membership Verification"
echo "=========================================="
MEMBERSHIP=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "echo 'LIST_MEM' | nc localhost 5002 2>/dev/null" 2>/dev/null)

if [ -n "$MEMBERSHIP" ]; then
    COUNT=$(echo "$MEMBERSHIP" | grep -c "Member " || echo "0")
    echo "$MEMBERSHIP"
    echo ""
    echo "Total nodes: $COUNT / 10"
    
    if [ $COUNT -eq 10 ]; then
        echo ""
        echo "✓✓✓ SUCCESS - All 10 nodes are in the cluster! ✓✓✓"
    else
        echo ""
        echo "⚠ Some nodes may still be joining. Wait 10 seconds and check:"
        echo "  ssh $SSH_USERNAME@$LEADER 'echo LIST_MEM | nc localhost 5002'"
    fi
else
    echo "✗ Could not retrieve membership list"
fi

echo "=========================================="

