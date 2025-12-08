import json
import struct

# Message Types
MSG_TYPE_CONTROL = 1
MSG_TYPE_DATA = 2
MSG_TYPE_ACK = 3

# Control Commands
CMD_ASSIGN_TASK = "ASSIGN"
CMD_KILL_TASK = "KILL"
CMD_START_TASK = "START"
CMD_STOP_TASK = "STOP"
CMD_TASK_STARTED = "TASK_STARTED" # Worker -> Leader: Task started with PID
CMD_TASK_STOPPED = "TASK_STOPPED" # Worker -> Leader: Task stopped/ended
CMD_UPDATE_UPSTREAM = "UPDATE_UPSTREAM" # Tell a task where its upstream tasks are
CMD_UPDATE_DOWNSTREAM = "UPDATE_DOWNSTREAM" # Tell a task where its downstream tasks are
CMD_REPORT_METRIC = "REPORT_METRIC" # Task reports metrics to RM
CMD_UPDATE_MEMBERSHIP = "UPDATE_MEMBERSHIP" # Worker updates task with membership list

def send_msg(sock, msg_type, payload):
    """
    Sends a message with a header: [Length (4 bytes)][Type (1 byte)][Payload]
    """
    payload_bytes = json.dumps(payload).encode('utf-8')
    header = struct.pack('>IB', len(payload_bytes), msg_type)
    sock.sendall(header + payload_bytes)

def recv_msg(sock):
    """
    Receives a message. Returns (msg_type, payload_dict)
    """
    header_data = recv_all(sock, 5)
    if not header_data:
        return None, None
    length, msg_type = struct.unpack('>IB', header_data)
    payload_bytes = recv_all(sock, length)
    if not payload_bytes:
        return None, None
    return msg_type, json.loads(payload_bytes.decode('utf-8'))

def recv_all(sock, n):
    """
    Helper to receive exactly n bytes
    """
    data = b''
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            return None
        data += packet
    return data
