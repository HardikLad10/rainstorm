# RainStorm: Distributed Stream Processing Framework

## Project Overview

**RainStorm** is a production-grade distributed stream processing framework designed for real-time data analysis across a cluster of up to 10 virtual machines. Built from scratch in Python, RainStorm enables continuous processing of data streams with guaranteed exactly-once semantics, automatic fault tolerance, and dynamic resource scaling—similar to industry frameworks like Apache Storm and Spark Streaming.

## Core Architecture

### System Design
- **Leader-Worker Architecture**: Centralized coordination with distributed task execution
- **Multi-Stage Pipeline Processing**: Supports up to 3 processing stages with configurable parallelism
- **Hash-Based Partitioning**: Ensures even data distribution across tasks using MD5-based consistent hashing
- **Protocol-Based Communication**: Custom TCP protocol for reliable message passing between stages

### Key Components

1. **Leader Node**
   - Task scheduling and lifecycle management
   - Resource Manager for autoscaling decisions
   - Failure detection and automatic task recovery
   - Real-time metrics aggregation from all workers

2. **Worker Nodes**
   - Execute processing tasks assigned by leader
   - Local task monitoring and health reporting
   - Integration with HyDFS for data persistence

3. **Task Manager**
   - Per-task execution engine with operator loading
   - Write-Ahead Logging (WAL) for exactly-once semantics
   - Retransmission mechanism for guaranteed delivery
   - Rate limiting and metrics collection

## Technical Features

### 1. Exactly-Once Semantics
- **Write-Ahead Logging (WAL)**: Each task maintains an append-only log in HyDFS tracking processed tuples
- **Duplicate Detection**: Tuple IDs enable automatic duplicate rejection at receiving tasks
- **Acknowledgment Protocol**: End-to-end ACK mechanism ensures tuple delivery confirmation
- **Failure Recovery**: Restarted tasks replay WAL to restore state and prevent duplicate processing
- **Result**: Zero duplicate outputs even under task failures, verified through automated testing

### 2. Dynamic Autoscaling
- **Resource Manager**: Centralized monitoring of per-stage processing rates
- **Watermark-Based Scaling**: 
  - Scale up when load exceeds high watermark (HW) tuples/sec per task
  - Scale down when load drops below low watermark (LW) tuples/sec per task
- **Sub-5 Second Response**: Autoscaling decisions made within 5 seconds of threshold breach
- **Per-Stage Monitoring**: Independent scaling decisions for each processing stage
- **Load Balancing**: New tasks automatically integrated into hash partitioning scheme

### 3. Fault Tolerance
- **Automatic Task Recovery**: Leader detects failures and restarts tasks on available workers
- **State Persistence**: WAL files enable seamless state restoration after crashes
- **Identity Preservation**: Restarted tasks inherit original task IDs for log file continuity
- **Zero Data Loss**: Exactly-once semantics guarantee no tuple loss during failures

### 4. Operator Framework
- **Transform Operators**: Apply user-defined functions to each tuple (e.g., string replacement)
- **Filter Operators**: Selectively pass tuples based on conditions (e.g., pattern matching)
- **AggregateByKey Operators**: Maintain running state per key (e.g., count, sum, average)
- **Dynamic Loading**: Operators loaded as Python modules at runtime for flexibility

## Performance Characteristics

- **Throughput**: Processed 100+ tuples/second with configurable input rates
- **Latency**: Sub-second tuple processing with continuous streaming output
- **Scalability**: Supports 3+ tasks per stage across 10-node cluster
- **Recovery Time**: Task restarts complete within seconds, maintaining pipeline continuity

## Integration Components

### HyDFS Integration
- Distributed file system for input data storage
- WAL persistence for exactly-once guarantees
- Output file appending for final results
- Replication ensures data durability

### MP2 Membership Protocol
- Gossip-based membership management
- Worker discovery and health monitoring
- Cluster topology awareness

## Testing & Validation

### Test Scenarios
1. **Correctness Testing**: Verified output matches expected results with 100% accuracy
2. **Failure Recovery**: Validated exactly-once semantics under task failures (zero duplicates)
3. **Autoscaling**: Confirmed dynamic scaling within 5-second response window
4. **Performance**: Processed datasets within 30±error seconds at 100 tuples/sec

### Validation Metrics
- **Duplicate Detection**: `sort | uniq -c` verification shows zero duplicates
- **Output Correctness**: `diff` comparison confirms identical results with/without failures
- **Autoscaling Accuracy**: Leader logs show correct scale-up/down decisions based on load

## Technical Highlights

### Design Patterns
- **Producer-Consumer**: Queue-based tuple passing between stages
- **Observer Pattern**: Metrics reporting from tasks to leader
- **Strategy Pattern**: Pluggable operator framework
- **State Machine**: Task lifecycle management (start → running → failed → restarted)

### Concurrency & Threading
- Multi-threaded task execution with thread-safe data structures
- Lock-based synchronization for shared state
- Non-blocking I/O for network communication
- Background threads for metrics, WAL flushing, and retransmission

### Data Structures
- Hash maps for tuple tracking (processed, acked, pending)
- Queues for buffered I/O operations
- Consistent hashing for load-balanced routing

## Deployment & Operations

- **Multi-VM Deployment**: Scripts for automated cluster setup across 10 VMs
- **Logging**: Comprehensive timestamped logs for debugging and monitoring
- **Command Interface**: Interactive leader console for task management
- **Health Monitoring**: Real-time metrics reporting and visualization

## Project Impact

This project demonstrates mastery of:
- **Distributed Systems**: Leader-worker coordination, consensus, failure handling
- **Stream Processing**: Real-time data pipelines, backpressure, rate limiting
- **Fault Tolerance**: Exactly-once semantics, state recovery, duplicate detection
- **System Design**: Scalable architecture, resource management, performance optimization
- **Software Engineering**: Protocol design, modular architecture, comprehensive testing

## Technologies Used

- **Language**: Python 3.12
- **Networking**: TCP sockets, custom protocol implementation
- **Concurrency**: Threading, locks, queues
- **Storage**: HyDFS (distributed file system)
- **Architecture**: Microservices, event-driven processing

---

*This project was developed as part of a graduate-level distributed systems course, implementing a production-quality stream processing framework from scratch.*



