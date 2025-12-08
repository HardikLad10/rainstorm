#!/bin/bash
# Comprehensive HyDFS Startup and Verification Script
# This script starts HyDFS on all VMs and verifies everything is working

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

LEADER="fa25-cs425-8901.cs.illinois.edu"
PYTHON="python3.12 -u"
MAX_WAIT=60  # Maximum wait time for nodes to join

echo "=========================================="
echo "  HyDFS Cluster Startup & Verification"
echo "=========================================="
echo ""

# Step 1: Clean up any existing processes
echo "[Step 1] Cleaning up old processes..."
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$VM" \
        "pkill -9 -f hydfs_service.py 2>/dev/null; pkill -9 -f python3.12.*hydfs_service 2>/dev/null" &
done
wait
sleep 3
echo "✓ Cleanup complete"
echo ""

# Step 2: Start Leader
echo "[Step 2] Starting Leader ($LEADER)..."
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$LEADER" \
    "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $LEADER >hydfs.log 2>&1 &"
sleep 5

# Verify leader is running
if ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$LEADER" \
    "pgrep -f 'python3.12.*hydfs_service' >/dev/null 2>&1"; then
    echo "✓ Leader is running"
else
    echo "✗ ERROR: Leader failed to start!"
    exit 1
fi
echo ""

# Step 3: Start all Workers
echo "[Step 3] Starting Workers..."
WORKER_COUNT=0
for i in 02 03 04 05 06 07 08 09 10; do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$VM" \
        "cd ~/mp4 && nohup $PYTHON hydfs_service.py --port 5000 --introducer $LEADER:5000 --ip $VM >hydfs.log 2>&1 &"
    ((WORKER_COUNT++))
    if [ $((WORKER_COUNT % 3)) -eq 0 ]; then
        echo "  Started $WORKER_COUNT/9 workers..."
    fi
done
echo "✓ All worker start commands sent"
echo ""

# Step 4: Wait for nodes to join and verify membership
echo "[Step 4] Waiting for nodes to join cluster..."
echo "  (This may take up to 30 seconds)"
echo ""

MEMBERSHIP_SIZE=0
ATTEMPTS=0
MAX_ATTEMPTS=30

while [ $MEMBERSHIP_SIZE -lt $SERVER_COUNT ] && [ $ATTEMPTS -lt $MAX_ATTEMPTS ]; do
    sleep 2
    ((ATTEMPTS++))
    
    # Get membership list from leader
    MEMBERSHIP=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$LEADER" \
        "echo 'LIST_MEM' | nc localhost 5002 2>/dev/null" 2>/dev/null)
    
    if [ $? -eq 0 ] && [ -n "$MEMBERSHIP" ]; then
        MEMBERSHIP_SIZE=$(echo "$MEMBERSHIP" | grep -c "Member " || echo "0")
        if [ $MEMBERSHIP_SIZE -gt 0 ]; then
            echo "  Attempt $ATTEMPTS: Found $MEMBERSHIP_SIZE/$SERVER_COUNT nodes"
        fi
    else
        echo "  Attempt $ATTEMPTS: Waiting for membership to initialize..."
    fi
done

echo ""

# Step 5: Final membership verification
echo "[Step 5] Final Membership Verification"
echo "=========================================="
FINAL_MEMBERSHIP=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$LEADER" \
    "echo 'LIST_MEM' | nc localhost 5002 2>/dev/null" 2>/dev/null)

if [ -n "$FINAL_MEMBERSHIP" ]; then
    echo "$FINAL_MEMBERSHIP"
    FINAL_COUNT=$(echo "$FINAL_MEMBERSHIP" | grep -c "Member " || echo "0")
    echo ""
    echo "Total nodes in membership: $FINAL_COUNT"
else
    echo "ERROR: Could not retrieve membership list!"
    FINAL_COUNT=0
fi
echo ""

# Step 6: Verify all processes are running
echo "[Step 6] Verifying Processes on All VMs"
echo "=========================================="
RUNNING=0
NOT_RUNNING=()

for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    if ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_USERNAME@$VM" \
        "pgrep -f 'python3.12.*hydfs_service' >/dev/null 2>&1"; then
        echo "✓ $VM - Running"
        ((RUNNING++))
    else
        echo "✗ $VM - NOT running"
        NOT_RUNNING+=("$VM")
    fi
done
echo ""

# Step 7: Verify storage directories
echo "[Step 7] Verifying Storage Directories"
echo "=========================================="
STORAGE_OK=0
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    STORAGE_CHECK=$(ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "cd ~/mp4 && ls -d storage_* 2>/dev/null | head -1" 2>/dev/null)
    if [ -n "$STORAGE_CHECK" ]; then
        echo "✓ $VM - Storage directory exists"
        ((STORAGE_OK++))
    else
        echo "⚠ $VM - Storage directory not found (may be created on first use)"
    fi
done
echo ""

# Step 8: Verify gRPC servers (check logs instead of ports)
echo "[Step 8] Verifying gRPC Servers"
echo "=========================================="
GRPC_OK=0
for i in $(seq -w 01 $SERVER_COUNT); do
    VM="${SERVER_PREFIX}${i}.cs.illinois.edu"
    if ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$VM" \
        "cd ~/mp4 && grep -q 'Server started on.*5300' hydfs.log 2>/dev/null"; then
        echo "✓ $VM - gRPC server started"
        ((GRPC_OK++))
    else
        echo "⚠ $VM - gRPC status unknown (check logs)"
    fi
done
echo ""

# Step 9: Test connectivity from a worker (simplified)
echo "[Step 9] Testing Worker Connectivity"
echo "=========================================="
TEST_VM="${SERVER_PREFIX}02.cs.illinois.edu"
echo "Testing control port on $TEST_VM..."
if ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$SSH_USERNAME@$TEST_VM" \
    "echo 'LIST_MEM' | nc localhost 5002 2>/dev/null | grep -q 'Member '" 2>/dev/null; then
    echo "✓ $TEST_VM control port is accessible"
else
    echo "⚠ $TEST_VM control port test inconclusive (may need more time)"
fi
echo ""

# Final Summary
echo "=========================================="
echo "  SUMMARY"
echo "=========================================="
echo "Processes Running:     $RUNNING / $SERVER_COUNT"
echo "Membership Size:       $FINAL_COUNT / $SERVER_COUNT"
echo "Storage Directories:   $STORAGE_OK / $SERVER_COUNT"
echo "gRPC Servers:          $GRPC_OK / $SERVER_COUNT"
echo ""

if [ $FINAL_COUNT -lt $SERVER_COUNT ]; then
    echo "⚠ Membership still growing - wait 10-15 seconds and run:"
    echo "  ssh $SSH_USERNAME@$LEADER 'echo LIST_MEM | nc localhost 5002'"
    echo ""
fi

if [ $RUNNING -eq $SERVER_COUNT ] && [ $FINAL_COUNT -eq $SERVER_COUNT ]; then
    echo "✓✓✓ ALL CHECKS PASSED - HyDFS is ready! ✓✓✓"
    echo ""
    echo "You can now test upload/download:"
    echo "  Upload:  python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv"
    echo "  Download: python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get dataset1.csv downloaded_dataset1.csv"
    exit 0
else
    echo "⚠⚠⚠ SOME CHECKS FAILED ⚠⚠⚠"
    if [ ${#NOT_RUNNING[@]} -gt 0 ]; then
        echo "VMs not running: ${NOT_RUNNING[*]}"
    fi
    if [ $FINAL_COUNT -lt $SERVER_COUNT ]; then
        echo "Membership incomplete: $FINAL_COUNT/$SERVER_COUNT nodes"
    fi
    exit 1
fi

