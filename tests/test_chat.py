from multiprocessing import Pipe

import pytest
from cryptography.exceptions import InvalidTag

from run_chat import receive_message, send_message


def test_aborted_send_writes_nothing():
    sender, receiver = Pipe()
    with sender, receiver, pytest.raises(PermissionError):
        try:
            send_message(sender, None, "aborted", "Alice", "hello")
        finally:
            assert not receiver.poll()


def test_wrong_session_rejected():
    sender, receiver = Pipe()
    with sender, receiver:
        key = bytes(range(16))
        send_message(sender, key, "first", "Alice", "hello")
        with pytest.raises(InvalidTag):
            receive_message(receiver, key, "next", "Alice")
