"""Bring up the loopback device of a fresh network namespace (no ``ip`` needed).

Run inside ``unshare -rn`` before capabilities are dropped: code that binds or connects
to 127.0.0.1 keeps working while every other interface is absent.
"""
import fcntl
import socket
import struct

SIOCGIFFLAGS, SIOCSIFFLAGS, IFF_UP = 0x8913, 0x8914, 0x1

if __name__ == "__main__":
    with socket.socket() as s:
        flags = struct.unpack("16sH14s", fcntl.ioctl(s, SIOCGIFFLAGS, struct.pack("16sH14s", b"lo", 0, b"")))[1]
        fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sH14s", b"lo", flags | IFF_UP, b""))
