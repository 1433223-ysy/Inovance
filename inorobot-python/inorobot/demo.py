"""Loopback demonstration of the documented request/response and permit lifecycle."""

import socketserver
from threading import Thread

from .client import Client


class _Peer(socketserver.StreamRequestHandler):
    def handle(self):
        permitted = False
        output = 0
        data = bytearray()
        while chunk := self.request.recv(512):
            data.extend(chunk)
            while (end := data.find(b"$$")) >= 0:
                wire = bytes(data[:end])
                del data[:end + 2]
                if wire == b"@@AcqPermit":
                    permitted, reply = True, "ok"
                elif wire == b"@@RemovePermit":
                    permitted, reply = False, "ok"
                elif wire in (b"@@Set_DO 0 1", b"@@Set_DO 0 0") and permitted:
                    output, reply = int(wire[-1:]), "ok"
                elif wire == b"@@Get_DO 0":
                    reply = f"={output}"
                else:
                    reply = "e1:unsupported in demo"
                self.request.sendall(f"##{reply}$$".encode("ascii"))


def run_demo():
    with socketserver.TCPServer(("127.0.0.1", 0), _Peer) as server:
        thread = Thread(target=server.handle_request, daemon=True)
        thread.start()
        with Client(*server.server_address) as client:
            before = client.query("Get_DO", 0)
            client.acquire()
            try:
                client.set_digital_output(0, True)
                after = client.query("Get_DO", 0)
            finally:
                client.release()
        thread.join(timeout=5)
        return {"backend": "loopback-demo", "DO0_before": before, "DO0_after": after}
