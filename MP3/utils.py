import json
import hashlib
import asyncio

def parse_config_json(config_file):
    """
    Opens a configuration file, returns ip and port of introducer
    """

    try:
        with open(config_file, 'r') as file:
            data = json.load(file)
            global introducer_ip, introducer_port
            introducer_ip = data["IP"]
            introducer_port = data["port"]
    except FileNotFoundError:
        print(f"File not found: {config_file}")

    return introducer_ip, introducer_port

def get_ip_port(subset):
    """
    Given a subset of the membership list, returns the host 
    and port numbers of those nodes UDP server
    """

    hosts_to_send = []  # to be returned
    # subset could consist of multiple nodes
    for item in subset:
        # item[0] refers to the node_id
        host = item[0].split("_")[0]    # first part is the hostname
        port = item[0].split("_")[1]    # second part is the port number
        hosts_to_send.append((host, port))
    return hosts_to_send
    
def hash_key(key):
    hash_object = hashlib.sha256(key.encode('utf-8'))
    hex_digest = hash_object.hexdigest()
    return int(hex_digest, 16)

def find_successor(nodes_list, file_name, num_replicas=0):
    # hashing file and nodes
    file_hash = hash_key(file_name)
    hashed_nodes = [(hash_key(node), node) for node in nodes_list]
    hashed_nodes.sort(key=lambda x:x[0])

    # searching through the ring
    succ_idx = None
    for i, (nhash, n) in enumerate(hashed_nodes):
        if file_hash <= nhash:
            succ_idx = i
            break
    
    if succ_idx is None:
        succ_idx = 0

    # Collect primary + replica nodes (wrap around ring)
    replicas = []
    total_nodes = len(hashed_nodes)
    for i in range(num_replicas + 1):
        idx = (succ_idx + i) % total_nodes
        replicas.append(hashed_nodes[idx][1])

    # wrap-around
    return replicas

def get_ids(nodes_list, file_name=None):
    if file_name:
        file_hash = hash_key(file_name)
    hashed_nodes = [(hash_key(node), node) for node in nodes_list]
    hashed_nodes.sort(key=lambda x:x[0])

    if file_name:
        return file_hash, hashed_nodes
    else:
        return hashed_nodes

def compare_appends(primary_appends, replica_appends):

    # Convert each list of dicts into sets of tuples for comparison
    primary_set = {(entry['client_vm'], entry['counter']) for entry in primary_appends}
    replica_set = {(entry['client_vm'], entry['counter']) for entry in replica_appends}

    # Compute set differences
    missing_in_replica = [
        {'client_vm': vm, 'counter': cnt}
        for (vm, cnt) in primary_set - replica_set
    ]
    extra_in_replica = [
        {'client_vm': vm, 'counter': cnt}
        for (vm, cnt) in replica_set - primary_set
    ]

    return missing_in_replica, extra_in_replica


