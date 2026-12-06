"""Experimental two-endpoint BB84 + ML-KEM-768 authenticated handshake."""
import hashlib
import hmac

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey, MLKEM768PublicKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SUITE = b"Quantify/BB84+ML-KEM-768/HKDF-SHA256/v1"


def _send(link, auth_key, context, payload):
    link.send_bytes(hmac.digest(auth_key, context + payload, "sha256") + payload)


def _receive(link, auth_key, context):
    if not link.poll(10):
        raise TimeoutError("Hybrid handshake timed out")
    packet = link.recv_bytes(4096)
    tag, payload = packet[:32], packet[32:]
    if not hmac.compare_digest(tag, hmac.digest(auth_key, context + payload, "sha256")):
        raise PermissionError("Peer authentication failed")
    return payload


def establish(link, role, sid, qkd_key, auth_key):
    """Called inside each endpoint. Only public KEM data and MACs cross the pipe."""
    if not qkd_key or len(qkd_key) != 16 or len(auth_key) < 32:
        raise PermissionError("Accepted BB84 key and provisioned authentication key required")
    ctx = SUITE + bytes.fromhex(sid)
    if role == "Bob":
        private = MLKEM768PrivateKey.generate()
        public = private.public_key().public_bytes_raw()
        _send(link, auth_key, ctx+b"Bob/offer", public)
        ciphertext = _receive(link, auth_key, ctx+public+b"Alice/response")
        secret = private.decapsulate(ciphertext)
    elif role == "Alice":
        public = _receive(link, auth_key, ctx+b"Bob/offer")
        secret, ciphertext = MLKEM768PublicKey.from_public_bytes(public).encapsulate()
        _send(link, auth_key, ctx+public+b"Alice/response", ciphertext)
    else:
        raise ValueError("Expected Alice or Bob")
    transcript = hashlib.sha256(ctx+public+ciphertext).digest()
    material = HKDF(algorithm=hashes.SHA256(), length=64, salt=transcript,
                    info=SUITE+b"/traffic+confirmation").derive(secret+qkd_key)
    traffic, confirm = material[:32], material[32:]
    peer = "Alice" if role == "Bob" else "Bob"
    _send(link, confirm, transcript+role.encode(), b"finished")
    if _receive(link, confirm, transcript+peer.encode()) != b"finished":
        raise PermissionError("Key confirmation failed")
    return traffic
