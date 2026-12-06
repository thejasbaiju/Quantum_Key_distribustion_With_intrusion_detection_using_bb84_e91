import pytest

from detection.postprocess import ProcessingAbort, _message, _open, process_pair


PSK = bytes(range(32))


def test_reconciliation_and_amplification():
    alice = [0, 1] * 800
    bob = alice.copy()
    for i in range(0, len(bob), 15):
        bob[i] ^= 1
    a, b = process_pair("test", alice, bob, 0.05, PSK, PSK)
    assert a == b and len(a) == 16


def test_uncorrected_errors_and_insufficient_bits_and_wrong_psk():
    bits = [0] * 1600
    for candidate, receiver_key in [([1, 1] + bits[2:], PSK), (bits, b"x"*32)]:
        with pytest.raises(ProcessingAbort):
            process_pair("test", bits, candidate, 0.05, PSK, receiver_key)
    with pytest.raises(ProcessingAbort):
        process_pair("test", bits[:128], bits[:128], 0.05, PSK, PSK)


def test_tamper_and_cross_session_replay():
    wire, tag = _message(PSK, "one", "offer", [1])
    for sid, data in [("two", wire), ("one", wire+b" ")]:
        with pytest.raises(ProcessingAbort):
            _open(PSK, sid, "offer", (data, tag))
