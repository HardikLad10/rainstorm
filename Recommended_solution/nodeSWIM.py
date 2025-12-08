# Standard Python Libraries
import socket
import argparse
import asyncio
import json
import struct
import time
import random
import logging
import threading
import os

# Local Files
from utils import parse_config_json, get_ip_port
from udp_server_ack import ServerProtocol 
from udp_client_ack import ClientProtocol
from config_SWIM import (T_FILTER, INTRODUCER_IP, INTRODUCER_PORT,
                            T_PING, MSG_DROP_RATE, SUSPICIONS_ON,
                            LOG_FREQ, LOG_FILE_NAME, PRINT_MEM_LIST, ENABLE_LEAVES)

# gRPC imports
import grpc
import query_pb2
import query_pb2_grpc


class QueryHandlerServicer(query_pb2_grpc.QueryHandlerServicer):

    def __init__(self, node):
        self.node = node

    async def query(self, request, context):
        """Called when a client sends a stream"""

        query_msg = request.query

        if query_msg == "list_mem":
            # displaying the membership list
            payload = {k: v for k, v in self.node.membership_list.items() if v["status"] != "FAILED"}
        elif query_msg == "list_self":
            # listing our self identifier
            payload = self.node.node_id
        elif query_msg == "display_suspects":
            # listing out the suspected nodes
            payload = {k: v for k, v in self.node.membership_list.items() if v["status"] == "SUSPECTED"}
        elif query_msg == "display_protocol":
            # displaying our protocol
            payload = {"protocol": "PingAck", "suspicions": SUSPICIONS_ON}
        else:
            # for not supported queries
            payload = {"type": "RESPONSE", "body": "No match"}

        return query_pb2.ResponseMsg(response=json.dumps(payload))

class Node:
    """
    Class that handles node operations
    for both introducer and regular nodes
    """

    def __init__(self, node_id, host, port, role):

        # membership lists to track all nodes 
        self.membership_list = {}
        self.membership_list_lock = asyncio.Lock()

        # writers to send JOIN messages to alive nodes (relevant for introducers)
        self.current_writers = set()

        # information about the node
        self.role = role
        self.ip_addr = host
        self.port_num = port
        self.node_id = node_id
        self.local_clock = 0
        self.leave_status = False

        # setting up the logger for this node
        os.makedirs(LOG_FILE_NAME, exist_ok = True)
        logging.basicConfig(filename=f"{LOG_FILE_NAME}/{node_id}.log",
                            format='%(asctime)s %(message)s',
                            level=logging.INFO)
        self.logger = logging.getLogger(f"{node_id}")
    
    def wait_for_leaves(self):
        """If user types 'leave', node removed from all membership lists"""
        print("Waiting for user to type in LEAVE!")
        user_input = input()
        if user_input == "leave":
            self.leave_status = True

    async def log_membership_list(self):
        """
        Monitors the membership list frequently to look for failures or timeouts
        """

        while True:
            print(self.membership_list)
            await asyncio.sleep(LOG_FREQ)    # logs frequently 

    async def increment_local_clock(self):
        """
        Increments the node's local clock every 1 second
        """

        while True:
            self.local_clock += 1   
            await asyncio.sleep(1)

    async def handle_new_node_join(self, reader, writer):
        """
        Introducer handles new node joining
        Source: https://docs.python.org/3/library/asyncio-stream.html
        """

        # read the payload length and then read to get message
        payload_len = await reader.readexactly(4)           # to get the 4-byte prefix length
        payload_len = struct.unpack("!I", payload_len)[0]   # Source: https://docs.python.org/3/library/struct.html
        data = await reader.readexactly(payload_len)        # to get the actual message
        message = json.loads(data.decode())
        addr = writer.get_extra_info('peername')

        # adding this to the introducer's membership list
        async with self.membership_list_lock:
            if SUSPICIONS_ON:
                self.membership_list[message['node_id']] = {"status": "ALIVE", "incarnation": 0, "timestamp": self.local_clock}
            else:
                self.membership_list[message['node_id']] = {"status": "ALIVE"}
        
        # send the full membership list to the newly joined node
        send_data = json.dumps(self.membership_list).encode()
        writer.write(struct.pack("!I", len(send_data))) # write length
        writer.write(send_data)                         # write data
        await writer.drain()

        # Send a JOIN message to current members
        failed_writers = []
        for w in self.current_writers:
            print("Sending a JOIN message!")
            msg_join = {
                "type": "JOIN",
                "node_id": message['node_id'],
            }
            data = json.dumps(msg_join).encode()
            try:
                w.write(struct.pack("!I", len(data)))   # write length
                w.write(data)                           # write data
                await w.drain()
            except Exception as e:
                print("Could not send JOIN message")
                failed_writers.append(w)
                w.close()
        
        # remove the failed writers from current writers
        for w in failed_writers:
            self.current_writers.remove(w)

        # adding the recently joined writer to current_writers
        self.current_writers.add(writer) 

    async def updates_from_introducer(self, reader):
        """
        Normal nodes listen from the introducer to update
        their membership lists when new nodes join
        """

        while True:
            # waits for response from the server for membership list update
            payload_len = await reader.readexactly(4)
            payload_len = struct.unpack("!I", payload_len)[0]
            data = await reader.readexactly(payload_len)
            message = json.loads(data.decode())

            if 'type' in message:
                if message['type'] == "JOIN":
                    # add to the membership list
                    async with self.membership_list_lock:
                        if SUSPICIONS_ON:
                            self.membership_list[message['node_id']] = {"status": "ALIVE", "timestamp": self.local_clock, "incarnation": 0}
                        else:
                            self.membership_list[message['node_id']] = {"status": "ALIVE"}
            else:
                # we are recently introduced node receiving the full list
                async with self.membership_list_lock:
                    self.membership_list = message

    async def handle_SWIM_updates(self, recv_dict):
        """
        Handles merge logic following the SWIM protocol
        """

        # Handle SWIM updates
        async with self.membership_list_lock:
            # adding a new key to the membership list if needed
            for recv_key in list(recv_dict.keys()):
                if recv_key not in self.membership_list.keys():
                        # not in the current dictionary, add it
                        self.membership_list[recv_key] = recv_dict[recv_key]
                        self.membership_list[recv_key]["timestamp"] = self.local_clock

            # Updating the nodes in our membership list following SWIM
            for curr_key in list(self.membership_list.keys()):
                if curr_key in recv_dict:
                    # responding to our node being suspected by incrementing incarnation
                    if curr_key == self.node_id and recv_dict[curr_key]['status'] == "SUSPECTED":
                        self.logger.info(f"Responding to a Suspicion")
                        self.logger.info(f"Recv: {recv_dict}")
                        self.logger.info(f"Before update: {self.membership_list}")
                        self.membership_list[curr_key]['status'] = "ALIVE"
                        if self.membership_list[curr_key]['incarnation'] > recv_dict[curr_key]['incarnation']:
                            self.logger.info(f"Already up to date!")
                        else:
                            self.membership_list[curr_key]['incarnation'] = recv_dict[curr_key]['incarnation'] + 1
                            self.membership_list[curr_key]['timestamp'] = self.local_clock
                        self.logger.info(f"After update: {self.membership_list}")
                    
                    # For other nodes
                    if recv_dict[curr_key]['status'] == "ALIVE":
                        # ALIVE overriding SUSPECTED if ALIVE has higher inc value
                        if self.membership_list[curr_key]['status'] == "SUSPECTED" and \
                            self.membership_list[curr_key]['incarnation'] < recv_dict[curr_key]["incarnation"]:
                                self.logger.info("Alive overriding suspect message")
                                self.logger.info(f"Recv: {recv_dict}")
                                self.logger.info(f"Before update: {self.membership_list}")
                                self.membership_list[curr_key]['status'] = "ALIVE"
                                self.membership_list[curr_key]['incarnation'] = recv_dict[curr_key]["incarnation"]
                                self.membership_list[curr_key]['timestamp'] = self.local_clock # update local clock (recent update)
                                self.logger.info(f"After update: {self.membership_list}")
                        # ALIVE overriding ALIVE if more recent inc value
                        elif self.membership_list[curr_key]['status'] == "ALIVE" and \
                            self.membership_list[curr_key]['incarnation'] < recv_dict[curr_key]["incarnation"]:
                                self.logger.info("Alive overriding alive message")
                                self.membership_list[curr_key]['incarnation'] = recv_dict[curr_key]["incarnation"]
                                self.membership_list[curr_key]['timestamp'] = self.local_clock # update local clock (recent update)
                    elif recv_dict[curr_key]['status'] == "SUSPECTED":
                        # SUSPECTED overriding ALIVE if >= inc value
                        if self.membership_list[curr_key]['status'] == "ALIVE" and \
                            self.membership_list[curr_key]['incarnation'] <= recv_dict[curr_key]["incarnation"]:
                                self.logger.info("Suspect overriding alive message")
                                print("Suspect overriding alive message")
                                self.logger.info(f"Recv: {recv_dict}")
                                self.logger.info(f"Before update: {self.membership_list}")
                                self.membership_list[curr_key]['status'] = "SUSPECTED"
                                self.membership_list[curr_key]['incarnation'] = recv_dict[curr_key]["incarnation"]
                                self.membership_list[curr_key]['timestamp'] = self.local_clock # update local clock (recent update)
                                self.logger.info(f"After update: {self.membership_list}")
                        # SUSPECTED overriding SUSPECTED with higher recent inc number
                        elif self.membership_list[curr_key]['status'] == "SUSPECTED" and \
                                self.membership_list[curr_key]['incarnation'] < recv_dict[curr_key]["incarnation"]:
                                    self.logger.info("Suspect overriding suspect message")
                                    self.membership_list[curr_key]['incarnation'] = recv_dict[curr_key]["incarnation"] 
                                    self.membership_list[curr_key]['timestamp'] = self.local_clock # update local clock (recent update)

    async def send_ping_ack(self):
        """
        Shuffles list and sends ping messages and expecting ack messages in response.
        Incorproates piggybacking, and updates state if timeout generated.
        """

        while not self.leave_status:
            mod_membership_list = [k for k, v in self.membership_list.items() if k != self.node_id and v['status'] != "FAILED"]
            random.shuffle(mod_membership_list)
            for node_id in mod_membership_list:
                loop = asyncio.get_running_loop()
      
                # Sending the ping message over
                if SUSPICIONS_ON:
                    # sending the most recent updates (piggybacking)
                    membership_list_to_send = {k: v for k, v in self.membership_list.items() if self.local_clock - v['timestamp'] < T_FILTER}
                    msg_ping = {
                        "type": "PING",
                        "body": membership_list_to_send
                    }
                else:
                    msg_ping = {
                        "type": "PING"
                    }

                message = json.dumps(msg_ping) 
                message_bytes = message.encode("utf-8")

                on_con_lost = loop.create_future()
                host = node_id.split("_")[0]    # first part is the hostname
                port = node_id.split("_")[1]    # second part is port number
                transport, protocol = await loop.create_datagram_endpoint(
                    lambda: ClientProtocol(message, on_con_lost),
                    remote_addr=(host, int(port) + 100))
                self.logger.info(f"Bytes sent: {20 + 8 + len(message_bytes)}")

                # Source: https://docs.python.org/3/library/asyncio-task.html
                try:
                    response = await asyncio.wait_for(protocol.ack_future, timeout=T_PING)
                    if response:
                        if SUSPICIONS_ON:
                            recv_dict = json.loads(response)["body"]
                            await self.handle_SWIM_updates(recv_dict) # Handle SWIM updates
                            async with self.membership_list_lock:
                                try:
                                    if self.membership_list[node_id]['status'] != "FAILED":
                                        self.membership_list[node_id]['status'] = "ALIVE"   # since we received an ack in response
                                        self.membership_list[node_id]['timestamp'] = self.local_clock   # update for new status    
                                except Exception as e:
                                    print(f"Exception: {e}")          
                except asyncio.TimeoutError:
                    print("Timed out!")
                    # Changing the status of node
                    async with self.membership_list_lock:
                        if SUSPICIONS_ON:
                            if node_id in self.membership_list:
                                try:
                                    node_status = self.membership_list[node_id]['status']
                                    if node_status == "SUSPECTED":
                                        self.membership_list[node_id]['status'] = "FAILED"
                                        self.membership_list[node_id]['timestamp'] = self.local_clock   # update for new status
                                        self.logger.info(f"Marking node {node_id} as FAILED!")
                                        print(f"Marking node {node_id} as FAILED!")
                                    elif node_status == "ALIVE":
                                        self.membership_list[node_id]['status'] = "SUSPECTED"
                                        self.membership_list[node_id]['timestamp'] = self.local_clock   # update for new status
                                        self.logger.info(f"Marking node {node_id} as SUSPECTED!")
                                        print(f"Marking node {node_id} as SUSPECTED!")
                                except Exception as e:
                                    print(f"Exception: {e}")

                        else:
                            try:
                                self.membership_list[node_id]['status'] = "FAILED"
                                self.logger.info(f"Marking node {node_id} as FAILED!")
                            except Exception as e:
                                print(f"Exception: {e}")
                finally:
                    transport.close()
            await asyncio.sleep(T_PING)

        # Broadcast the leave message to our membership list using UDP sicne we are leaving
        other_nodes = {k: v for k, v in self.membership_list.items() if k != self.node_id}
        for node_id in other_nodes:
            loop = asyncio.get_running_loop()
      
            # Sending the ping message over
            msg_leave = {
                "type": "LEAVE",
                "body": self.node_id
            }
            message = json.dumps(msg_leave)
            message_bytes = message.encode("utf-8") 

            on_con_lost = loop.create_future()
            host = node_id.split("_")[0]    # first part is the hostname
            port = node_id.split("_")[1]    # second part is port number
            transport, protocol = await loop.create_datagram_endpoint(
                lambda: ClientProtocol(message, on_con_lost),
                remote_addr=(host, int(port) + 100))
            self.logger.info(f"Bytes sent: {20 + 8 + len(message_bytes)}")
            transport.close()

    async def run(self):
        """
        Main driver for the node
        Source: https://docs.python.org/3/library/asyncio-stream.html
        """

        # to handle command-line inputs
        query_server = grpc.aio.server()
        query_pb2_grpc.add_QueryHandlerServicer_to_server(QueryHandlerServicer(self), query_server)
        query_server.add_insecure_port(f"{self.ip_addr}:{str(int(self.port_num)+ 200)}")
        await query_server.start()

        print("About to setup the node!")

        # Setup the node
        if self.role == "introducer":
            print("We are the introducer!")
            if SUSPICIONS_ON:
                self.membership_list[self.node_id] = {"status": "ALIVE", 'incarnation': 0, "timestamp": self.local_clock} # introducer adds itself to membership list
            else:
                self.membership_list[self.node_id] = {"status": "ALIVE"} # introducer adds itself to membership list
            server = await asyncio.start_server(
            self.handle_new_node_join, self.ip_addr, self.port_num)
            addrs = ', '.join(str(sock.getsockname()) for sock in server.sockets)
            print(f'Introducer serving on {addrs}')
            server_task = asyncio.create_task(server.serve_forever())
        else:
            print("We are trying to connect to the introducer")
            reader, writer = await asyncio.open_connection(INTRODUCER_IP, int(INTRODUCER_PORT)) # connect to the introducer
            print("Finished connecting to the introducer")

            # send the INTRODUCE message to the introducer
            payload_msg = {
                "type": "INTRODUCE",
                "ip_addr": self.ip_addr,
                "host": self.port_num,
                "node_id": self.node_id
            }
            data = json.dumps(payload_msg).encode()
            writer.write(struct.pack("!I", len(data)))  # send the length
            writer.write(data)                          # send the data
            await writer.drain()

            introducer_client_task = asyncio.create_task(self.updates_from_introducer(reader))  # run background task to listen from introducer

        # wait for user input when user types "leave"

        if ENABLE_LEAVES:
            user_input_thread = threading.Thread(target=self.wait_for_leaves)
            user_input_thread.start()

        # launch these background tasks
        send_ping_ack = asyncio.create_task(self.send_ping_ack())               # send ping-ack messages in the background
        update_clock_task = asyncio.create_task(self.increment_local_clock())   # update the clock in the background (freshness)

        if PRINT_MEM_LIST:
            log_membership_list = asyncio.create_task(self.log_membership_list())   # log the membership screen for debugging

        # wait for these tasks to finish
        await asyncio.gather(
            send_ping_ack
        )

async def ack_main(ip_addr, port_num, node_id):
    loop = asyncio.get_running_loop()

    if ip_addr == INTRODUCER_IP and port_num == INTRODUCER_PORT:
        # this is the introducer & it starts a TCP server waiting for new JOINS
        node = Node(node_id = node_id, host = ip_addr, port = port_num, role="introducer")
    else:
        # this is a regular node joining the system, introduces itself to the introducer
        node = Node(node_id = node_id, host = ip_addr, port = port_num, role="regular")

    # setting up a UDP for each node listening on their respective ips and ports
    transport, protocol = await loop.create_datagram_endpoint(
        lambda: ServerProtocol(node, MSG_DROP_RATE, SUSPICIONS_ON),
        local_addr=(ip_addr, int(port_num) + 100))

    await node.run()

if __name__ == "__main__":
    
    # Set up argument parsing
    parser = argparse.ArgumentParser()
    parser.add_argument('ip_addr') 
    parser.add_argument('port')
    parser.add_argument('--drop_rate', type=float, default=0.0)
    parser.add_argument('--suspicion', action="store_true")
    parser.add_argument('--print_members', action="store_true")
    parser.add_argument('--log_file_name', type=str, default="logs")
    parser.add_argument('--enable_leaves', action="store_true")
    args = parser.parse_args()

    INTRODUCER_IP, INTRODUCER_PORT = parse_config_json("config.json")
    MSG_DROP_RATE = args.drop_rate
    SUSPICIONS_ON = args.suspicion
    LOG_FILE_NAME = args.log_file_name
    PRINT_MEM_LIST = args.print_members
    ENABLE_LEAVES = args.enable_leaves

    # creating the unique node ID
    current_timestamp = time.time()
    node_id = f"{args.ip_addr}_{args.port}_{current_timestamp}"
    asyncio.run(ack_main(args.ip_addr, args.port, node_id))
