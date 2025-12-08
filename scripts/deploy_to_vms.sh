#!/bin/bash
# Deploy mp4_8 directory to all 10 VMs using ssh vm* aliases
# Preserves directory name as mp4_8

# Configuration
REMOTE_DIR="~/mp4_8"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VM_COUNT=10

echo "========================================"
echo "  Deploying mp4_8 to $VM_COUNT VMs"
echo "========================================"
echo "Local Dir: $PROJECT_DIR"
echo "Remote Dir: $REMOTE_DIR"
echo ""

# Rsync options:
# -a: archive mode (preserves permissions, timestamps, etc.)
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
    --exclude='local_logs/' \
    --exclude='outputs/'"

# Deploy to each VM
FAILED_VMS=()
SUCCESS_VMS=()

for i in $(seq 1 $VM_COUNT); do
    VM="VM$i"
    echo "----------------------------------------"
    echo "[$i/$VM_COUNT] Deploying to $VM..."
    
    # First create the directory if it doesn't exist
    if ! ssh -o ConnectTimeout=10 -o StrictHostKeyChecking=no "$VM" "mkdir -p $REMOTE_DIR" 2>/dev/null; then
        echo "✗ $VM - FAILED (SSH connection error)"
        FAILED_VMS+=("$VM")
        continue
    fi
    
    # Rsync the directory
    if rsync $RSYNC_OPTS -e "ssh -o ConnectTimeout=30 -o StrictHostKeyChecking=no" \
        "$PROJECT_DIR/" "$VM:$REMOTE_DIR/" 2>&1; then
        echo "✓ $VM - SUCCESS"
        SUCCESS_VMS+=("$VM")
    else
        echo "✗ $VM - FAILED (rsync error)"
        FAILED_VMS+=("$VM")
    fi
done

echo ""
echo "========================================"
echo "  Deployment Summary"
echo "========================================"
echo "Total VMs: $VM_COUNT"
echo "Success: ${#SUCCESS_VMS[@]}"
echo "Failed: ${#FAILED_VMS[@]}"

if [ ${#SUCCESS_VMS[@]} -gt 0 ]; then
    echo ""
    echo "Successful VMs:"
    for VM in "${SUCCESS_VMS[@]}"; do
        echo "  ✓ $VM"
    done
fi

if [ ${#FAILED_VMS[@]} -gt 0 ]; then
    echo ""
    echo "Failed VMs:"
    for VM in "${FAILED_VMS[@]}"; do
        echo "  ✗ $VM"
    done
    echo ""
    echo "To retry failed VMs individually, run:"
    for VM in "${FAILED_VMS[@]}"; do
        echo "  rsync -avz --delete --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \"$PROJECT_DIR/\" \"$VM:$REMOTE_DIR/\""
    done
fi

echo ""
echo "========================================"
echo "  Deployment Complete!"
echo "========================================"
echo ""
echo "To verify deployment on any VM, run:"
echo "  ssh VM1 'ls -la ~/mp4_8'"
echo ""

