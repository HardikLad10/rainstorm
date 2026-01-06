# RainStorm Quick Start Guide

One-page reference for getting RainStorm running quickly.

## ⚡ 30-Second Setup

```bash
# 1. Install dependencies
pip install grpcio grpcio-tools protobuf aiofiles aioconsole pyyaml

# 2. Start HyDFS on all nodes
python3.12 hydfs_service.py --port 5000 --introducer <LEADER_IP>:5000 --ip <NODE_IP>

# 3. Upload dataset (Leader only)
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 put dataset/dataset1.csv dataset1.csv

# 4. Start Leader
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 op_filter.py "Sign,2" op_count.py "None" \
  dataset1.csv output true false 100

# 5. Start Workers
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <WORKER_IP> \
  --hydfs_mp2_port 5000

# 6. Start processing (in Leader console)
start
```

## 📋 Common Commands

### Cluster Management

```bash
# Check HyDFS membership
echo 'LIST_MEM' | nc <LEADER_IP> 5002

# List files in HyDFS
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 ls

# Download output
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get <FILE> ./output.txt
```

### Leader Console

```
start               # Begin processing
list_tasks          # Show all tasks
list_workers        # Show all workers
kill_task <VM> <PID>  # Kill a task (testing)
```

### Cleanup

```bash
# Kill all processes
pkill -f rainstorm.py
pkill -f hydfs_service.py

# Remove logs
rm -f rainstorm_*.log task_*.log *_wal.log.local
```

## 🎯 Common Use Cases

### Filter & Count

```bash
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 \
  op_filter.py "PATTERN,COLUMN" op_count.py "None" \
  dataset1.csv output true false 100
```

### Filter & Transform

```bash
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 \
  op_filter.py "PATTERN" op_transform.py "None" \
  dataset1.csv output false false 100
```

### With Autoscaling

```bash
python3.12 rainstorm.py --port 6000 --introducer <LEADER_IP>:6000 --ip <LEADER_IP> \
  --hydfs_mp2_port 5000 2 3 \
  op_filter.py "PATTERN" op_transform.py "None" \
  dataset2.csv output false true 100 50 150
```

## 🔍 Verification

```bash
# Check output correctness
python3.12 hydfs_tool.py --hydfs_mp2_port 5000 get output ./result.txt
wc -l ./result.txt

# Check for duplicates (should be 0)
sort ./result.txt | uniq -d | wc -l

# View counts
sort ./result.txt | uniq -c | sort -rn | head -10
```

## 🚨 Troubleshooting

| Problem | Solution |
|---------|----------|
| Port in use | `lsof -ti :6000 \| xargs kill -9` |
| Workers won't join | Wait 5-10s, check HyDFS membership |
| Empty output | Verify dataset uploaded, pattern matches |
| Task crashes | Check `task_*.log` for errors |

## 💡 Pro Tips

- Always start HyDFS before RainStorm
- Wait 5-10 seconds after starting workers before typing `start`
- Use `list_tasks` before `start` to verify assignments
- Check leader logs for autoscaling/failure events: `tail -f rainstorm_*.log`
- For exactly-once testing, kill stage0 tasks only (not source or stateful)

## 📊 Parameter Reference

| Param | Description | Example |
|-------|-------------|---------|
| `NSTAGES` | Processing stages | `2` |
| `NTASKS` | Tasks per stage | `3` |
| `OP_EXE` | Operator file | `op_filter.py` |
| `OP_ARGS` | Operator args | `"Sign,2"` |
| `SRC_FILE` | Input (HyDFS) | `dataset1.csv` |
| `DEST_FILE` | Output (HyDFS) | `output` |
| `EXACTLY_ONCE` | Exactly-once mode | `true`/`false` |
| `AUTOSCALE` | Autoscaling mode | `true`/`false` |
| `INPUT_RATE` | Tuples/sec | `100` |
| `LW` | Low watermark | `50` |
| `HW` | High watermark | `150` |

---

For full documentation, see [README.md](README.md)


