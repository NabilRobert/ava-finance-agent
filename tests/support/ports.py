"""Ports for the servers the e2e stacks start (web/e2e/stack.py)."""

import socket


def bound_socket(host: str) -> socket.socket:
    """A socket bound to a free port on `host`, to hand to the server still open (bug 194). A
    port found free and closed again could be taken by something else before the server
    bound it: "address already in use" when two stacks start at once."""
    listening = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listening.bind((host, 0))
    return listening


def port_of(listening: socket.socket) -> int:
    return int(listening.getsockname()[1])
