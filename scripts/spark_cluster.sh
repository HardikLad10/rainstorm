#!/bin/bash
#
# Spark Cluster Controller - hlad2
# Distributed Processing Framework for CS425 MP4
# Controls master/worker nodes and submits PySpark jobs
#

# Exit on error
set -e

# ============================================================================
# CONFIGURATION LOADER
# ============================================================================
CURRENT_SCRIPT_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(cd "$CURRENT_SCRIPT_PATH/.." && pwd)"

load_config() {
    local cfg_file="$BASE_DIR/config.env"
    if [[ -f "$cfg_file" ]]; then
        source "$cfg_file"
    else
        echo "[ERROR] Missing configuration: $cfg_file"
        return 1
    fi
}

load_config || exit 1

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

# Build SSH target string for a given VM number
get_ssh_target() {
    local vm_id=$1
    printf "%s@%s%02d.cs.illinois.edu" "$SSH_USERNAME" "$SERVER_PREFIX" "$vm_id"
}

# Execute command on remote VM
remote_exec() {
    local target=$1
    shift
    ssh -T -o ConnectTimeout=10 "$target" "$@"
}

# Copy file to remote VM
remote_copy() {
    local src=$1
    local target=$2
    scp -q "$src" "$target"
}

# Print formatted message (to stderr so it doesn't interfere with return values)
log_msg() {
    local level=$1
    local msg=$2
    case $level in
        INFO)  echo "[INFO] $msg" >&2 ;;
        OK)    echo "[OK] $msg" >&2 ;;
        WARN)  echo "[WARN] $msg" >&2 ;;
        ERROR) echo "[ERROR] $msg" >&2 ;;
        *)     echo "$msg" >&2 ;;
    esac
}

# ============================================================================
# CLUSTER CONTROL FUNCTIONS
# ============================================================================

# Launch the Spark master daemon on VM1
launch_master_node() {
    log_msg INFO "Initializing Spark Master on VM1..."
    local master_target=$(get_ssh_target 1)
    
    # Stop any existing master, then start fresh (redirect all output to stderr)
    remote_exec "$master_target" "
        cd ~/spark/sbin
        ./stop-master.sh 2>/dev/null || true
        sleep 2
        ./start-master.sh
    " >&2
    
    local master_addr="spark://${SERVER_PREFIX}01.cs.illinois.edu:7077"
    log_msg OK "Master running at $master_addr"
    # Only this goes to stdout for capture
    echo "$master_addr"
}

# Launch worker daemons on VMs 2 through N
launch_worker_nodes() {
    local master_addr=$1
    log_msg INFO "Starting workers on VMs 2-$SERVER_COUNT..."
    
    local pids=()
    for vm_id in $(seq 2 $SERVER_COUNT); do
        local worker_target=$(get_ssh_target $vm_id)
        (
            remote_exec "$worker_target" "
                cd ~/spark/sbin
                ./stop-worker.sh 2>/dev/null || true
                sleep 1
                ./start-worker.sh $master_addr
            " 2>/dev/null
            log_msg OK "Worker VM$vm_id connected"
        ) &
        pids+=($!)
    done
    
    # Wait for all workers to start
    for pid in "${pids[@]}"; do
        wait $pid 2>/dev/null
    done
    
    log_msg OK "All workers initialized"
}

# Shutdown all Spark processes across the cluster
shutdown_cluster() {
    log_msg INFO "Shutting down Spark cluster..."
    
    for vm_id in $(seq 1 $SERVER_COUNT); do
        local target=$(get_ssh_target $vm_id)
        (
            remote_exec "$target" "
                ~/spark/sbin/stop-worker.sh 2>/dev/null
                ~/spark/sbin/stop-master.sh 2>/dev/null
            " 2>/dev/null
        ) &
    done
    wait
    
    log_msg OK "Cluster shutdown complete"
}

# ============================================================================
# JOB SUBMISSION
# ============================================================================

submit_spark_job() {
    if [[ $# -lt 4 ]]; then
        cat << USAGE
Spark Job Submission
====================
Usage: $0 job <stages> <parallelism> <operation1> <op1_param> [operation2] [op2_param] <input_csv> [output_dir]

Parameters:
  stages      - Number of processing stages (1 or 2)
  parallelism - Number of parallel tasks/partitions
  operation1  - First operation: filter, identity, transform
  op1_param   - Parameter for first operation
  operation2  - Second operation: count, filter, transform
  op2_param   - Parameter for second operation (column index for count)
  input_csv   - Input CSV filename
  output_dir  - Output directory name (optional)

Examples:
  $0 job 2 9 filter 'demon' count '3' movies.csv output
  $0 job 1 5 filter 'en' '' dataset.csv results
USAGE
        return 1
    fi
    
    local stage_count=$1
    local task_count=$2
    shift 2
    
    local master_addr="spark://${SERVER_PREFIX}01.cs.illinois.edu:7077"
    local driver_vm=$(get_ssh_target 1)
    
    log_msg INFO "Submitting job: stages=$stage_count, tasks=$task_count"
    
    # Construct spark-submit command with all arguments
    local spark_cmd="cd ~/mp4 && "
    spark_cmd+="export PYSPARK_PYTHON=python3.12 && "
    spark_cmd+="export PYSPARK_DRIVER_PYTHON=python3.12 && "
    spark_cmd+="~/spark/bin/spark-submit "
    spark_cmd+="--master $master_addr "
    spark_cmd+="scripts/spark_job.py $master_addr $stage_count $task_count"
    
    # Append remaining arguments with proper escaping
    for param in "$@"; do
        local escaped_param=$(printf '%s' "$param" | sed "s/'/'\\\\''/g")
        spark_cmd+=" '$escaped_param'"
    done
    
    # Execute and filter noise
    remote_exec "$driver_vm" "$spark_cmd" 2>&1 | grep -v "incubator modules" || true
}

# ============================================================================
# DATA MANAGEMENT
# ============================================================================

distribute_dataset() {
    local data_file=$1
    
    if [[ -z "$data_file" ]]; then
        log_msg ERROR "Usage: $0 upload <filename>"
        return 1
    fi
    
    if [[ ! -f "$data_file" ]]; then
        log_msg ERROR "File not found: $data_file"
        return 1
    fi
    
    local basename_file=$(basename "$data_file")
    log_msg INFO "Distributing '$basename_file' to all nodes..."
    
    for vm_id in $(seq 1 $SERVER_COUNT); do
        local target=$(get_ssh_target $vm_id)
        (
            remote_exec "$target" "mkdir -p ~/mp4/datasets; rm -f ~/mp4/datasets/$basename_file" 2>/dev/null
            remote_copy "$data_file" "$target:~/mp4/datasets/"
            log_msg OK "VM$vm_id: uploaded"
        ) &
    done
    wait
    
    log_msg OK "Dataset distributed to ~/mp4/datasets/$basename_file"
}

distribute_job_scripts() {
    log_msg INFO "Distributing job scripts..."
    
    local script_file="$CURRENT_SCRIPT_PATH/spark_job.py"
    if [[ ! -f "$script_file" ]]; then
        log_msg ERROR "spark_job.py not found in $CURRENT_SCRIPT_PATH"
        return 1
    fi
    
    for vm_id in $(seq 1 $SERVER_COUNT); do
        local target=$(get_ssh_target $vm_id)
        (
            remote_exec "$target" "mkdir -p ~/mp4/scripts" 2>/dev/null
            remote_copy "$script_file" "$target:~/mp4/scripts/"
        ) &
    done
    wait
    
    log_msg OK "Scripts deployed to all nodes"
}

# ============================================================================
# CLUSTER MONITORING
# ============================================================================

check_installation() {
    log_msg INFO "Checking Spark installation across cluster..."
    echo ""
    
    for vm_id in $(seq 1 $SERVER_COUNT); do
        local target=$(get_ssh_target $vm_id)
        local spark_exists=$(remote_exec "$target" "test -f ~/spark/bin/spark-submit && echo yes || echo no" 2>/dev/null)
        
        if [[ "$spark_exists" == "yes" ]]; then
            local ver=$(remote_exec "$target" "~/spark/bin/spark-submit --version 2>&1 | grep -o 'version [0-9.]*' | head -1" 2>/dev/null)
            printf "  VM%-2d: [OK] Spark %s\n" "$vm_id" "$ver"
        else
            printf "  VM%-2d: [MISSING]\n" "$vm_id"
        fi
    done
    echo ""
}

show_cluster_status() {
    log_msg INFO "Cluster Status"
    echo ""
    echo "  Master UI: http://${SERVER_PREFIX}01.cs.illinois.edu:8080"
    echo ""
    
    for vm_id in $(seq 1 $SERVER_COUNT); do
        local target=$(get_ssh_target $vm_id)
        local proc_count=$(remote_exec "$target" "pgrep -fc 'org.apache.spark' 2>/dev/null || echo 0")
        
        if [[ "$proc_count" -gt 0 ]]; then
            printf "  VM%-2d: ACTIVE (%d processes)\n" "$vm_id" "$proc_count"
        else
            printf "  VM%-2d: INACTIVE\n" "$vm_id"
        fi
    done
    echo ""
}

setup_python_env() {
    log_msg INFO "Configuring Python 3.12 for PySpark..."
    
    for vm_id in $(seq 1 $SERVER_COUNT); do
        local target=$(get_ssh_target $vm_id)
        remote_exec "$target" "
            # Update spark-env.sh
            cfg_file=~/spark/conf/spark-env.sh
            [[ ! -f \$cfg_file ]] && cp ~/spark/conf/spark-env.sh.template \$cfg_file 2>/dev/null || touch \$cfg_file
            sed -i '/PYSPARK.*PYTHON/d' \$cfg_file
            echo 'export PYSPARK_PYTHON=python3.12' >> \$cfg_file
            echo 'export PYSPARK_DRIVER_PYTHON=python3.12' >> \$cfg_file
        " 2>/dev/null
        log_msg OK "VM$vm_id configured"
    done
}

# ============================================================================
# COMMAND DISPATCHER
# ============================================================================

print_help() {
    cat << HELP

Spark Cluster Controller - hlad2
================================

Commands:
  start         Initialize master (VM1) and workers (VM2-10)
  stop          Terminate all Spark processes
  status        Display cluster health
  verify        Check Spark installation on all VMs
  
  upload <file> Distribute dataset to all nodes
  scripts       Deploy spark_job.py to all nodes
  python        Configure Python 3.12 for PySpark
  
  job <args>    Submit a Spark job (run '$0 job' for details)

Workflow Example:
  $0 verify                    # Check installation
  $0 upload movies.csv         # Upload data
  $0 scripts                   # Deploy job code
  $0 start                     # Launch cluster
  $0 job 2 9 filter 'demon' count '3' movies.csv out
  $0 stop                      # Shutdown

HELP
}

# Main command router
case "${1:-help}" in
    start)
        # Start master first and get its URL
        master_url=$(launch_master_node)
        sleep 3
        # Start all workers connecting to master
        launch_worker_nodes "$master_url"
        echo ""
        echo "[OK] Cluster ready!"
        echo "  Web UI: http://${SERVER_PREFIX}01.cs.illinois.edu:8080"
        ;;
    stop)
        shutdown_cluster
        ;;
    status)
        show_cluster_status
        ;;
    verify)
        check_installation
        ;;
    upload)
        distribute_dataset "$2"
        ;;
    scripts)
        distribute_job_scripts
        ;;
    python)
        setup_python_env
        ;;
    job)
        shift
        submit_spark_job "$@"
        ;;
    help|--help|-h|*)
        print_help
        ;;
esac
