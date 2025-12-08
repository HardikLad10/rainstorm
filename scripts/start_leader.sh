#!/bin/bash
# Start HyDFS Leader on VM1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

LEADER="fa25-cs425-8901.cs.illinois.edu"
PYTHON="python3.12 -u"

echo "Starting HyDFS Leader on $LEADER..."
echo ""

# Kill any existing processes
echo "[1] Cleaning up old processes..."
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "cd ~/mp4 && pkill -9 -f hydfs_service.py 2>/dev/null; pkill -9 -f python3.12.*hydfs_service 2>/dev/null; sleep 1; lsof -ti:5000 2>/dev/null | xargs kill -9 2>/dev/null; sleep 1; echo 'Cleanup done'"

# Start the service
echo "[2] Starting HyDFS service..."
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $LEADER >hydfs.log 2>&1 &"

sleep 3

# Verify it's running
echo "[3] Verifying service..."
if ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "pgrep -f 'python3.12.*hydfs_service' >/dev/null 2>&1"; then
    echo "✓ Service is running"
    echo ""
    echo "Check logs:"
    echo "  ssh $SSH_USERNAME@$LEADER 'tail -f ~/mp4/hydfs.log'"
    echo ""
    echo "Check membership:"
    echo "  ssh $SSH_USERNAME@$LEADER 'echo LIST_MEM | nc localhost 5002'"
else
    echo "✗ Service failed to start"
    echo ""
    echo "Check logs for errors:"
    echo "  ssh $SSH_USERNAME@$LEADER 'tail -20 ~/mp4/hydfs.log'"
    exit 1
fi

