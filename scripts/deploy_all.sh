#!/bin/bash
# Deploy code to all VMs using rsync

# Load configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

# Remote directory
REMOTE_DIR="~/mp4"

# Build VM list
VMS=()
for i in $(seq -w 01 $SERVER_COUNT); do
    VMS+=("${SERVER_PREFIX}${i}.cs.illinois.edu")
done

echo "========================================"
echo "  Deploying to ${#VMS[@]} VMs"
echo "========================================"
echo "Username: $SSH_USERNAME"
echo "Remote Dir: $REMOTE_DIR"
echo ""

# Rsync options:
# -a: archive mode (preserves permissions, etc.)
# -v: verbose
# -z: compress during transfer
# --delete: remove files on remote that don't exist locally
# --exclude: skip certain directories/files

RSYNC_OPTS="-avz --delete \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.log' \
    --exclude='.DS_Store' \
    --exclude='temp_*' \
    --exclude='mp4/'"

# Deploy to each VM
FAILED_VMS=()
for VM in "${VMS[@]}"; do
    echo "----------------------------------------"
    echo "Deploying to $VM..."
    
    # First create the directory if it doesn't exist
    ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no "$SSH_USERNAME@$VM" "mkdir -p $REMOTE_DIR" 2>/dev/null
    
    if rsync $RSYNC_OPTS -e "ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=no" \
        "$SCRIPT_DIR/../" "$SSH_USERNAME@$VM:$REMOTE_DIR/" 2>/dev/null; then
        echo "✓ $VM - SUCCESS"
    else
        echo "✗ $VM - FAILED"
        FAILED_VMS+=("$VM")
    fi
done

echo ""
echo "========================================"
echo "  Deployment Summary"
echo "========================================"
echo "Total VMs: ${#VMS[@]}"
echo "Success: $((${#VMS[@]} - ${#FAILED_VMS[@]}))"
echo "Failed: ${#FAILED_VMS[@]}"

if [ ${#FAILED_VMS[@]} -gt 0 ]; then
    echo ""
    echo "Failed VMs:"
    for VM in "${FAILED_VMS[@]}"; do
        echo "  - $VM"
    done
fi

echo ""
echo "Done!"

