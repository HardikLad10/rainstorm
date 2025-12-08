#!/bin/bash
#
# Setup Datasets on All VMs
# - Renames mp4_g82 to mp4
# - Creates datasets subfolder
# - Uploads all CSV files to datasets folder
#

USER=hlad2

VMS=(
  "fa25-cs425-8901.cs.illinois.edu"
  "fa25-cs425-8902.cs.illinois.edu"
  "fa25-cs425-8903.cs.illinois.edu"
  "fa25-cs425-8904.cs.illinois.edu"
  "fa25-cs425-8905.cs.illinois.edu"
  "fa25-cs425-8906.cs.illinois.edu"
  "fa25-cs425-8907.cs.illinois.edu"
  "fa25-cs425-8908.cs.illinois.edu"
  "fa25-cs425-8909.cs.illinois.edu"
  "fa25-cs425-8910.cs.illinois.edu"
)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# CSV files to upload
CSV_FILES=(
  "dataset1.csv"
  "dataset2.csv"
  "Latest 2025 movies Datasets.csv"
  "metacritic_Toppc_games.csv"
)

echo "========================================="
echo "Setting up datasets on all VMs"
echo "========================================="
echo ""

# Step 1: Reorganize directory structure on all VMs
echo "[Step 1] Reorganizing directory structure (mp4_g82 -> mp4/datasets)..."
echo ""

for vm in "${VMS[@]}"; do
  echo ">>> $vm"
  ssh -T "$USER@$vm" << 'ENDSSH'
    # Create new structure
    mkdir -p ~/mp4/datasets
    mkdir -p ~/mp4/scripts
    
    # Move existing files from mp4_g82 if it exists
    if [ -d ~/mp4_g82 ]; then
      # Move CSV files to datasets folder
      mv ~/mp4_g82/*.csv ~/mp4/datasets/ 2>/dev/null || true
      
      # Move scripts folder contents
      if [ -d ~/mp4_g82/scripts ]; then
        mv ~/mp4_g82/scripts/* ~/mp4/scripts/ 2>/dev/null || true
      fi
      
      # Remove old directory
      rm -rf ~/mp4_g82
      echo "  Migrated mp4_g82 -> mp4"
    else
      echo "  Created fresh mp4 structure"
    fi
    
    # Show current structure
    echo "  Contents of ~/mp4:"
    ls -la ~/mp4/ 2>/dev/null || echo "  (empty)"
    echo "  Contents of ~/mp4/datasets:"
    ls -la ~/mp4/datasets/ 2>/dev/null || echo "  (empty)"
ENDSSH
  echo ""
done

# Step 2: Upload all CSV files to all VMs
echo ""
echo "[Step 2] Uploading CSV files to all VMs..."
echo ""

for csv_file in "${CSV_FILES[@]}"; do
  if [ -f "$SCRIPT_DIR/$csv_file" ]; then
    echo ">>> Uploading '$csv_file' to all VMs..."
    for vm in "${VMS[@]}"; do
      scp -q "$SCRIPT_DIR/$csv_file" "$USER@$vm:~/mp4/datasets/" &
    done
    wait
    echo "    Done!"
  else
    echo ">>> SKIPPING '$csv_file' (not found locally)"
  fi
done

# Step 3: Upload scripts
echo ""
echo "[Step 3] Uploading spark_job.py to all VMs..."
if [ -f "$SCRIPT_DIR/scripts/spark_job.py" ]; then
  for vm in "${VMS[@]}"; do
    scp -q "$SCRIPT_DIR/scripts/spark_job.py" "$USER@$vm:~/mp4/scripts/" &
  done
  wait
  echo "    Done!"
else
  echo "    spark_job.py not found in $SCRIPT_DIR/scripts/"
fi

# Step 4: Verify
echo ""
echo "========================================="
echo "[Step 4] Verifying setup on all VMs..."
echo "========================================="
echo ""

for i in "${!VMS[@]}"; do
  vm="${VMS[$i]}"
  vm_num=$((i + 1))
  echo "VM$vm_num ($vm):"
  ssh -T "$USER@$vm" "ls -1 ~/mp4/datasets/ 2>/dev/null | head -10" | sed 's/^/  /'
  echo ""
done

echo "========================================="
echo "✅ Setup complete!"
echo ""
echo "New directory structure on all VMs:"
echo "  ~/mp4/"
echo "  ├── datasets/"
echo "  │   ├── dataset1.csv"
echo "  │   ├── dataset2.csv"
echo "  │   ├── Latest 2025 movies Datasets.csv"
echo "  │   └── metacritic_Toppc_games.csv"
echo "  └── scripts/"
echo "      └── spark_job.py"
echo "========================================="

