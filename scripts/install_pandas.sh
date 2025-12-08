#!/bin/bash

# Install pandas on all VMs for PySpark 4.0 compatibility
# Handles multiple Python versions and missing pip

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

install_on_vm() {
  local vm=$1
  echo ">>> [$vm] Installing pandas..."
  ssh -T "$USER@$vm" << 'ENDSSH'
    set -e
    
    # Find available Python - prefer python3.12, then python3
    if command -v python3.12 &> /dev/null; then
      PYTHON=python3.12
    elif command -v python3 &> /dev/null; then
      PYTHON=python3
    else
      echo "ERROR: No Python found!"
      exit 1
    fi
    
    echo "Using Python: $PYTHON ($($PYTHON --version))"
    
    # First, ensure pip is installed using ensurepip
    $PYTHON -m ensurepip --user 2>/dev/null || true
    
    # Install packages using the same Python
    $PYTHON -m pip install --user --upgrade pip 2>/dev/null || true
    $PYTHON -m pip install --user pandas pyarrow grpcio grpcio-status
    
    # Verify installation
    echo "Verifying pandas installation..."
    $PYTHON -c "import pandas; print(f'pandas {pandas.__version__} installed successfully')"
ENDSSH
  
  if [ $? -eq 0 ]; then
    echo "✅ [$vm] SUCCESS"
  else
    echo "❌ [$vm] FAILED"
  fi
  echo ""
}

echo "========================================="
echo "Installing pandas on all VMs..."
echo "========================================="
echo ""

# Run installations sequentially to see clear output
for vm in "${VMS[@]}"; do
  install_on_vm "$vm"
done

echo ""
echo "========================================="
echo "Final Verification - Checking all VMs..."
echo "========================================="

SUCCESS_COUNT=0
FAIL_COUNT=0

for vm in "${VMS[@]}"; do
  # Use the same Python detection logic for verification
  result=$(ssh -T "$USER@$vm" << 'ENDSSH' 2>&1
    if command -v python3.12 &> /dev/null; then
      python3.12 -c "import pandas; print(pandas.__version__)"
    else
      python3 -c "import pandas; print(pandas.__version__)"
    fi
ENDSSH
)
  if [[ $result =~ ^[0-9]+\.[0-9]+ ]]; then
    echo "✅ [$vm] pandas $result"
    ((SUCCESS_COUNT++))
  else
    echo "❌ [$vm] FAILED: $result"
    ((FAIL_COUNT++))
  fi
done

echo ""
echo "========================================="
echo "Summary: $SUCCESS_COUNT successful, $FAIL_COUNT failed"
echo "========================================="

if [ $FAIL_COUNT -eq 0 ]; then
  echo ""
  echo "🎉 All VMs ready! You can now run:"
  echo "   ./scripts/spark_cluster.sh run 2 9 filter 'Parking' count '7' dataset1.csv spark_output"
fi
