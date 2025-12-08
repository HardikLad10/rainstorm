import asyncio
import json
import random

from config_SWIM import T_FILTER

class ServerProtocol:
    """Source: https://docs.python.org/3/library/asyncio-protocol.html"""
    def __init__(self, node, drop_rate, suspicion):
        self.node = node
        self.drop_rate = drop_rate
        self.suspicion = suspicion

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        # handle the task in the background
        asyncio.create_task(self.handle_response(data, addr))

    async def handle_response(self, data, addr):
        message = data.decode()

        # handling leaves
        if json.loads(message)["type"] == "LEAVE":
            node_to_remove = json.loads(message)["body"]
            try:
                del self.node.membership_list[node_to_remove]
            except:
                print("Error removing from dictionary!")
        else:
            if self.suspicion:
                recv_dict = json.loads(message)["body"] # obtaining membership list from other node
                await self.node.handle_SWIM_updates(recv_dict) # will merge received dict with my current membership dict

                # piggybacking recent updates
                membership_list_to_send = {k: v for k, v in self.node.membership_list.items() if self.node.local_clock - v['timestamp'] < T_FILTER}
                msg_ack = {
                    "type": "ACK",
                    "body": membership_list_to_send
                }
            else:
                # send a simple ACK response if no suspicion
                msg_ack = {
                    "type": "ACK"
                }

            message = json.dumps(msg_ack).encode()

            # simulating message drops
            if random.random() > self.drop_rate:
                self.transport.sendto(message, addr)  # send an ACK respoonse
                