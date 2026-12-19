"""A fresh numeric loopback connection for each audit status call."""
import json
import socket

STATUS = b'{"cmd": "status"}\n'


def connect(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(4)
        sock.connect(('127.0.0.1', port))
        return sock
    except BaseException:
        sock.close()
        raise


def read(sock):
    buf = bytearray()
    while len(buf) < 1048576:
        chunk = sock.recv(16384)
        if not chunk:
            raise EOFError('incomplete status')
        buf.extend(chunk)
        if b'\n' in chunk:
            if not buf.endswith(b'\n') or buf.count(b'\n') != 1:
                raise ValueError('unexpected trailing data')
            if len(buf) <= 1048576:
                return buf
    raise ValueError('oversize status')


def status(port):
    with connect(port) as sock:
        sock.sendall(STATUS)
        return json.loads(read(sock))
