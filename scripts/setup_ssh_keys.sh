#!/bin/bash

# This script sets up passwordless SSH to all VMs
# Run this ONCE from your local machine

# Step 1: Generate SSH key if it doesn't exist
if [ ! -f ~/.ssh/id_rsa ]; then
    echo ">>> Generating SSH key..."
    ssh-keygen -t rsa -b 4096 -f ~/.ssh/id_rsa -N ""
else
    echo ">>> SSH key already exists at ~/.ssh/id_rsa"
fi

# Step 2: Add SSH config for VM aliases
echo ">>> Setting up SSH config..."
mkdir -p ~/.ssh
chmod 700 ~/.ssh

# Backup existing config if it exists
if [ -f ~/.ssh/config ]; then
    cp ~/.ssh/config ~/.ssh/config.backup
    echo ">>> Backed up existing config to ~/.ssh/config.backup"
fi

# Check if VM1 alias already exists
if grep -q "Host VM1" ~/.ssh/config 2>/dev/null; then
    echo ">>> VM aliases already exist in ~/.ssh/config"
else
    cat >> ~/.ssh/config << 'EOF'

# CS425 VMs
Host VM1
    HostName fa25-cs425-8901.cs.illinois.edu
    User hlad2

Host VM2
    HostName fa25-cs425-8902.cs.illinois.edu
    User hlad2

Host VM3
    HostName fa25-cs425-8903.cs.illinois.edu
    User hlad2

Host VM4
    HostName fa25-cs425-8904.cs.illinois.edu
    User hlad2

Host VM5
    HostName fa25-cs425-8905.cs.illinois.edu
    User hlad2

Host VM6
    HostName fa25-cs425-8906.cs.illinois.edu
    User hlad2

Host VM7
    HostName fa25-cs425-8907.cs.illinois.edu
    User hlad2

Host VM8
    HostName fa25-cs425-8908.cs.illinois.edu
    User hlad2

Host VM9
    HostName fa25-cs425-8909.cs.illinois.edu
    User hlad2

Host VM10
    HostName fa25-cs425-8910.cs.illinois.edu
    User hlad2
EOF
    echo ">>> Added VM aliases to ~/.ssh/config"
fi

chmod 600 ~/.ssh/config

# Step 3: Copy SSH key to all VMs (you'll need to enter password for each)
echo ""
echo ">>> Now copying SSH key to all VMs..."
echo ">>> You'll need to enter your password for each VM (this is the last time!)"
echo ""

VMS=("VM1" "VM2" "VM3" "VM4" "VM5" "VM6" "VM7" "VM8" "VM9" "VM10")

for vm in "${VMS[@]}"; do
    echo ">>> Copying key to $vm..."
    ssh-copy-id -o StrictHostKeyChecking=no "$vm"
    if [ $? -eq 0 ]; then
        echo "✅ Key copied to $vm successfully"
    else
        echo "❌ Failed to copy key to $vm"
    fi
    echo ""
done

echo ""
echo "========================================="
echo "✅ Setup complete!"
echo ""
echo "You can now SSH into any VM without a password:"
echo "  ssh VM1"
echo "  ssh VM2"
echo "  ... etc"
echo "========================================="
