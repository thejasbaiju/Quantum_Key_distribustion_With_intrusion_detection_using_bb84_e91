"""Local BB84 post-processing experiment under a symmetric-error model."""

import hashlib
import hmac
import json
import math
import secrets

from detection.key_rate import binary_entropy


class ProcessingAbort(ValueError):
    """No processed key can be released."""


def _message(psk, session, step, payload):
    wire = json.dumps([session, step, payload], separators=(",", ":")).encode()
    return wire, hmac.digest(psk, wire, "sha256")


def _open(psk, session, step, message):
    wire, tag = message
    if not hmac.compare_digest(tag, hmac.digest(psk, wire, "sha256")):
        raise ProcessingAbort("Classical message authentication failed")
    sid, label, payload = json.loads(wire)
    if (sid, label) != (session, step):
        raise ProcessingAbort("Unexpected session or protocol step")
    return payload


def _syndrome(block):
    syndrome = 0
    for index, bit in enumerate(block, 1):
        if bit:
            syndrome ^= index
    return syndrome


def _toeplitz(bits, seed, width):
    """Each output bit is the parity of a shifted random row times the input."""
    value = int("".join(map(str, bits)), 2)
    rows = int(seed, 16)
    result = 0
    for offset in range(width):
        result = (result << 1) | (((rows >> offset) & value).bit_count() % 2)
    return result.to_bytes(width // 8, "big")


def process_pair(session, alice, bob, upper, alice_psk, bob_psk):
    """Simulate the two endpoints exchanging authenticated public messages.

    Reconcile one error per 15-bit block. Confirm the corrected string with
    an independent 64-bit universal hash, then extract 128 bits. The budget
    uses the QBER upper bound as a model for phase error; this is an
    educational estimate, not a composable finite-key security proof.
    """
    if any(not isinstance(k, bytes) or len(k) < 32 for k in (alice_psk, bob_psk)):
        raise ProcessingAbort("Pre-shared authentication secrets must be at least 32 bytes")
    n = len(alice)
    if not n or len(bob) != n or not 0 <= upper < 0.5:
        raise ProcessingAbort("Invalid candidate length or error bound")
    blocks = (n + 14) // 15
    budget = math.floor(n * (1 - binary_entropy(upper))) - 4 * blocks - 64 - 64
    if budget < 128:
        raise ProcessingAbort("Insufficient bits after reconciliation, verification and privacy margin")

    syndromes = [_syndrome(alice[i:i+15]) for i in range(0, n, 15)]
    verify_seed = hex(secrets.randbits(n + 63))
    extract_seed = hex(secrets.randbits(n + 127))
    offer = _message(alice_psk, session, "alice-offer",
                     [syndromes, verify_seed, extract_seed])
    parities, bob_verify, bob_extract = _open(bob_psk, session, "alice-offer", offer)
    corrected = list(bob)
    for block, parity in enumerate(parities):
        start = block * 15
        position = parity ^ _syndrome(corrected[start:start+15])
        if position:
            index = start + position - 1
            if index >= n:
                raise ProcessingAbort("Error pattern exceeds final block")
            corrected[index] ^= 1

    digest = hashlib.sha256(offer[0]).hexdigest()
    reply = _message(bob_psk, session, "bob-confirm",
                     [digest, _toeplitz(corrected, bob_verify, 64).hex()])
    expected = [digest, _toeplitz(alice, verify_seed, 64).hex()]
    if _open(alice_psk, session, "bob-confirm", reply) != expected:
        raise ProcessingAbort("Reconciled candidates failed verification")
    accepted = _message(alice_psk, session, "alice-accept", digest)
    if _open(bob_psk, session, "alice-accept", accepted) != digest:
        raise ProcessingAbort("Final acknowledgement mismatch")
    return _toeplitz(alice, extract_seed, 128), _toeplitz(corrected, bob_extract, 128)
