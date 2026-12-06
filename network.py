"""
network.py

Online play: the connection between two computers.
"""

import json
import queue
import socket
import threading



def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"




# ------------------------------------------------------------------ network
class Net:
    """Newline-delimited JSON messages over a socket, read in a thread."""

    def __init__(self, sock):
        self.sock = sock
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = b""
        try:
            while True:
                data = self.sock.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        self.q.put(json.loads(line))
        except (OSError, ValueError):
            pass
        self.q.put({"t": "disconnect"})

    def send(self, msg):
        try:
            self.sock.sendall((json.dumps(msg) + "\n").encode())
        except OSError:
            pass

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
