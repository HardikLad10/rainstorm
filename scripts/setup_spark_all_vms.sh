#!/bin/bash

# Setup Apache Spark 4.0.1 on all VMs
# This script uploads, extracts, and configures Spark on all 10 VMs

USER=hlad2
SPARK_TGZ="spark-4.0.1-bin-hadoop3.tgz"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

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

# Check if tarball exists
if [ ! -f "$SCRIPT_DIR/$SPARK_TGZ" ]; then
  echo "Error: $SPARK_TGZ not found in $SCRIPT_DIR"
  exit 1
fi

echo "========================================="
echo "Setting up Apache Spark on all 10 VMs"
echo "Tarball: $SPARK_TGZ"
echo "========================================="
echo ""

for i in "${!VMS[@]}"; do
  vm="${VMS[$i]}"
  vm_num=$((i + 1))
  
  echo ">>> [VM $vm_num] $vm"
  echo "    Uploading Spark tarball..."
  
  # Remove old spark installation and upload new one
  ssh "$USER@$vm" "rm -rf ~/spark ~/spark-4.0.1-bin-hadoop3 ~/$SPARK_TGZ" 2>/dev/null
  scp "$SCRIPT_DIR/$SPARK_TGZ" "$USER@$vm:~/"
  
  if [ $? -ne 0 ]; then
    echo "    ❌ Failed to upload to $vm"
    continue
  fi
  
  echo "    Extracting and configuring..."
  ssh -T "$USER@$vm" << 'ENDSSH'
    cd ~
    
    # Extract Spark
    tar -xzf spark-4.0.1-bin-hadoop3.tgz
    mv spark-4.0.1-bin-hadoop3 spark
    rm -f spark-4.0.1-bin-hadoop3.tgz
    
    # Create spark-env.sh with Python 3.12 configuration
    cat > ~/spark/conf/spark-env.sh << 'EOF'
#!/usr/bin/env bash
export PYSPARK_PYTHON=python3.12
export PYSPARK_DRIVER_PYTHON=python3.12
export SPARK_HOME=~/spark
EOF
    chmod +x ~/spark/conf/spark-env.sh
    
    # Create empty spark-defaults.conf (clean slate)
    cat > ~/spark/conf/spark-defaults.conf << 'EOF'
# Spark configuration
spark.driver.memory=1g
spark.executor.memory=1g
EOF
    
    # Add to .bashrc if not already present
    if ! grep -q "SPARK_HOME" ~/.bashrc; then
      echo "" >> ~/.bashrc
      echo "# Spark environment variables" >> ~/.bashrc
      echo "export SPARK_HOME=~/spark" >> ~/.bashrc
      echo 'export PATH=$SPARK_HOME/bin:$PATH' >> ~/.bashrc
      echo "export PYSPARK_PYTHON=python3.12" >> ~/.bashrc
      echo "export PYSPARK_DRIVER_PYTHON=python3.12" >> ~/.bashrc
    fi
    
    # Verify installation
    if [ -f ~/spark/bin/spark-submit ]; then
      echo "    ✅ Spark installed successfully"
    else
      echo "    ❌ Spark installation failed"
    fi
ENDSSH
  
  echo ""
done

echo "========================================="
echo "Verifying Spark installation on all VMs..."
echo "========================================="

SUCCESS=0
FAIL=0

for i in "${!VMS[@]}"; do
  vm="${VMS[$i]}"
  vm_num=$((i + 1))
  
  version=$(ssh -T "$USER@$vm" "~/spark/bin/spark-submit --version 2>&1 | grep -m1 version" 2>/dev/null)
  
  if [ -n "$version" ]; then
    echo "✅ [VM $vm_num] $version"
    ((SUCCESS++))
  else
    echo "❌ [VM $vm_num] Spark not found or not working"
    ((FAIL++))
  fi
done

echo ""
echo "========================================="
echo "Summary: $SUCCESS successful, $FAIL failed"
echo "========================================="

if [ $SUCCESS -eq 10 ]; then
  echo ""
  echo "🎉 All VMs ready! Next steps:"
  echo ""
  echo "1. Upload dataset:     ./scripts/spark_cluster.sh upload_dataset dataset1.csv"
  echo "2. Upload job script:  ./scripts/spark_cluster.sh upload_scripts"
  echo "3. Start cluster:      ./scripts/spark_cluster.sh start"
  echo "4. Run job:            ./scripts/spark_cluster.sh run 2 9 filter 'Parking' count '7' dataset1.csv spark_output"
fi

