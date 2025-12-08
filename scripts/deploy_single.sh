#!/bin/bash
# Deploy code to a single VM (for quick testing)

# Load configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

if [ -z "$1" ]; then
    echo "Usage: $0 <vm_number>"
    echo "Example: $0 01   # deploys to fa25-cs425-8901"
    exit 1
fi

VM_NUM=$(printf "%02d" $1)
VM="${SERVER_PREFIX}${VM_NUM}.cs.illinois.edu"
REMOTE_DIR="~/mp4"

echo "Deploying to $VM..."

RSYNC_OPTS="-avz --delete \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.log' \
    --exclude='.DS_Store' \
    --exclude='temp_*' \
    --exclude='mp4/'"

ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no "$SSH_USERNAME@$VM" "mkdir -p $REMOTE_DIR"

rsync $RSYNC_OPTS -e "ssh -o StrictHostKeyChecking=no" \
    "$SCRIPT_DIR/../" "$SSH_USERNAME@$VM:$REMOTE_DIR/"

echo "Done!"

