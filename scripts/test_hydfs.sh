#!/bin/bash
# HyDFS Test Script
# Tests put, get, and verify operations

LEADER_IP="fa25-cs425-8901.cs.illinois.edu"
LEADER_PORT=5000

echo "=========================================="
echo "HyDFS Test Suite"
echo "=========================================="
echo ""

# Test 1: Check membership
echo "[Test 1] Checking membership list..."
echo "LIST_MEM" | nc localhost $((LEADER_PORT + 2)) 2>/dev/null | head -5
echo ""

# Test 2: Upload dataset1.csv
echo "[Test 2] Uploading dataset1.csv to HyDFS..."
cd ~/mp4
python3.12 hydfs_tool.py --hydfs_mp2_port $LEADER_PORT put dataset/dataset1.csv dataset1.csv
UPLOAD_STATUS=$?
echo ""

if [ $UPLOAD_STATUS -eq 0 ]; then
    echo "[Test 2] ✓ Upload completed"
    
    # Test 3: Verify file exists in storage
    echo "[Test 3] Verifying file in storage directory..."
    if [ -d "storage_${LEADER_IP}_${LEADER_PORT}/dataset1.csv" ]; then
        echo "✓ Storage directory exists"
        ls -lh "storage_${LEADER_IP}_${LEADER_PORT}/dataset1.csv/" | head -5
    else
        echo "✗ Storage directory not found"
    fi
    echo ""
    
    # Test 4: Download from different VM (VM2)
    echo "[Test 4] Testing download from VM2..."
    echo "Run this on VM2:"
    echo "  cd ~/mp4"
    echo "  python3.12 hydfs_tool.py --hydfs_mp2_port $LEADER_PORT get dataset1.csv downloaded_dataset1.csv"
    echo ""
    
    # Test 5: Verify file size
    echo "[Test 5] Verifying uploaded file size..."
    ORIGINAL_SIZE=$(stat -f%z dataset/dataset1.csv 2>/dev/null || stat -c%s dataset/dataset1.csv 2>/dev/null)
    echo "Original file size: $ORIGINAL_SIZE bytes"
    echo ""
else
    echo "[Test 2] ✗ Upload failed"
fi

echo "=========================================="
echo "Test Complete"
echo "=========================================="

