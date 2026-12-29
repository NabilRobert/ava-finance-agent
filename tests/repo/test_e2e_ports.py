"""The e2e stacks keep their ports from the moment they find them (bug 194)."""

import socket

import pytest

from tests.support.ports import bound_socket, port_of

HOST = "127.0.0.1"


def test_a_stacks_port_cant_be_taken_before_its_server_starts() -> None:
    with bound_socket(HOST) as listening, socket.socket() as squatter:
        with pytest.raises(OSError):
            squatter.bind((HOST, port_of(listening)))
