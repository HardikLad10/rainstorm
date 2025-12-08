import asyncio

class ClientProtocol:
    """
    Sources: 
        1. https://docs.python.org/3/library/asyncio-protocol.html
        2. https://docs.python.org/3/library/asyncio-future.html
    """
    def __init__(self, message, on_con_lost):
        self.message = message
        self.on_con_lost = on_con_lost
        self.transport = None
        loop = asyncio.get_running_loop()
        self.ack_future = loop.create_future()  # needed for timeouts

    def connection_made(self, transport):
        self.transport = transport
        self.transport.sendto(self.message.encode())

    def datagram_received(self, data, addr):
        """This will receive the ACK message!"""
        if not self.ack_future.done():
            self.ack_future.set_result(data.decode())   # mark future as done and set the result to the data received
        self.transport.close()

    def connection_lost(self, exc):
        self.on_con_lost.set_result(True)

    def error_received(self, exc):
        print('Error received:', exc)
        