#!/bin/bash
# Quick verification script - checks if HyDFS is working

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

LEADER="fa25-cs425-8901.cs.illinois.edu"

echo "=========================================="
echo "  Quick HyDFS Verification"
echo "=========================================="
echo ""

# Check membership
echo "[1] Checking membership list..."
MEMBERSHIP=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$LEADER" \
    "echo 'LIST_MEM' | nc localhost 5002 2>/dev/null" 2>/dev/null)

if [ -n "$MEMBERSHIP" ]; then
    COUNT=$(echo "$MEMBERSHIP" | grep -c "Member " || echo "0")
    echo "✓ Membership list retrieved"
    echo "  Nodes found: $COUNT"
    if [ $COUNT -eq 10 ]; then
        echo "  ✓ All 10 nodes present"
    else
        echo "  ⚠ Only $COUNT/10 nodes found"
    fi
else
    echo "✗ Could not retrieve membership list"
    echo "  Is hydfs_service.py running on $LEADER?"
fi
echo ""

# Check processes
echo "[2] Checking processes..."
RUNNING=0
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    if ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "pgrep -f 'python3.12.*hydfs_service' >/dev/null 2>&1"; then
        ((RUNNING++))
    fi
done
echo "  Processes running: $RUNNING/$SERVER_COUNT"
echo ""

# Test client connectivity
echo "[3] Testing client connectivity..."
TEST_VM="${SERVER_PREFIX}02.cs.illinois.edu"
RESULT=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$TEST_VM" \
    "cd ~/mp4 && timeout 5 python3.12 -c \"
import hydfs_client
import time
try:
    client = hydfs_client.HyDFSClient('test', 5000)
    time.sleep(2)
    size = len(client.membership_list)
    print('SUCCESS:', size)
except Exception as e:
    print('ERROR:', str(e))
\" 2>&1" 2>/dev/null)

if echo "$RESULT" | grep -q "SUCCESS:"; then
    SIZE=$(echo "$RESULT" | grep -o "SUCCESS: [0-9]*" | grep -o "[0-9]*")
    echo "✓ Client can connect"
    echo "  Membership size from client: $SIZE"
else
    echo "✗ Client connectivity test failed"
    echo "  Error: $RESULT"
fi
echo ""

echo "=========================================="
if [ $RUNNING -eq 10 ] && [ -n "$MEMBERSHIP" ]; then
    echo "✓ HyDFS appears to be running"
else
    echo "⚠ HyDFS may not be fully operational"
    echo "  Run ./start_and_verify_hydfs.sh to restart"
fi
echo "=========================================="

