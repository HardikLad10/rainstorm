#!/bin/bash
# Quick SSH to a VM

# Load configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

if [ -z "$1" ]; then
    echo "Usage: $0 <vm_number>"
    echo "Example: $0 01   # SSH to fa25-cs425-8901"
    echo ""
    echo "Available VMs:"
    for i in $(seq -w 01 $SERVER_COUNT); do
        echo "  $i -> ${SERVER_PREFIX}${i}.cs.illinois.edu"
    done
    exit 1
fi

VM_NUM=$(printf "%02d" $1)
VM="${SERVER_PREFIX}${VM_NUM}.cs.illinois.edu"

echo "Connecting to $VM..."
ssh -o StrictHostKeyChecking=no "$SSH_USERNAME@$VM"

