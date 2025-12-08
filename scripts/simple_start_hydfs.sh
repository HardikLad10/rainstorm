#!/bin/bash
# Simple, reliable HyDFS startup script

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

LEADER="fa25-cs425-8901.cs.illinois.edu"
PYTHON="python3.12 -u"

echo "=========================================="
echo "  Starting HyDFS Cluster"
echo "=========================================="
echo ""

# Kill old processes
echo "[1/4] Stopping old processes..."
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "pkill -9 -f hydfs_service.py 2>/dev/null" &
done
wait
sleep 2
echo "✓ Done"
echo ""

# Start Leader
echo "[2/4] Starting Leader..."
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $LEADER >hydfs.log 2>&1 &"
sleep 5
echo "✓ Leader started"
echo ""

# Start Workers
echo "[3/4] Starting Workers..."
for i in 02 03 04 05 06 07 08 09 10; do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $VM >hydfs.log 2>&1 &"
done
echo "✓ All workers started"
echo ""

# Wait and check
echo "[4/4] Waiting for cluster to form..."
echo "  (This takes 10-20 seconds)"
sleep 15

echo ""
echo "=========================================="
echo "  Verification"
echo "=========================================="

# Check membership
MEMBERSHIP=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "echo 'LIST_MEM' | nc localhost 5002 2>/dev/null" 2>/dev/null)

if [ -n "$MEMBERSHIP" ]; then
    COUNT=$(echo "$MEMBERSHIP" | grep -c "Member " || echo "0")
    echo "Membership list:"
    echo "$MEMBERSHIP" | head -10
    echo ""
    echo "Nodes found: $COUNT / $SERVER_COUNT"
    
    if [ $COUNT -eq $SERVER_COUNT ]; then
        echo ""
        echo "✓✓✓ SUCCESS - All nodes are in the cluster! ✓✓✓"
        echo ""
        echo "You can now test:"
        echo "  Upload:  python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv"
        echo "  Download: python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv downloaded_dataset1.csv"
    else
        echo ""
        echo "⚠ Some nodes may still be joining. Wait 10 seconds and check again:"
        echo "  ssh $SSH_USERNAME@$LEADER 'echo LIST_MEM | nc localhost 5002'"
    fi
else
    echo "✗ Could not retrieve membership list"
    echo "  Check if leader is running: ssh $SSH_USERNAME@$LEADER 'ps aux | grep hydfs_service'"
fi

echo "=========================================="

