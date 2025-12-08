#!/bin/bash
# Run a command on all VMs

# Load configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/config.env"

if [ -z "$1" ]; then
    echo "Usage: $0 <command>"
    echo "Example: $0 'cd ~/mp4 && python3 --version'"
    exit 1
fi

CMD="$1"

# Build VM list
VMS=()
for i in $(seq -w 01 $SERVER_COUNT); do
    VMS+=("${SERVER_PREFIX}${i}.cs.illinois.edu")
done

echo "Running on ${#VMS[@]} VMs: $CMD"
echo ""

for VM in "${VMS[@]}"; do
    echo "[$VM]"
    ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no "$SSH_USERNAME@$VM" "$CMD" 2>/dev/null
    echo ""
done

