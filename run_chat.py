"""Local two-process AES-GCM chat using BB84 simulation keys."""

import argparse
from multiprocessing import get_context
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def packet_context(sid, sender):
    return f"bb84-chat-v1/{sid}/{sender}".encode()


def send_message(link, key, sid, sender, text):
    if key is None:
        raise PermissionError("Session has no processed key")
    nonce = secrets.token_bytes(12)
    encrypted = AESGCM(key).encrypt(nonce, text.encode(), packet_context(sid, sender))
    link.send_bytes(nonce + encrypted)


def receive_message(link, key, sid, sender):
    if not link.poll(15):
        raise TimeoutError("Peer did not send a message")
    packet = link.recv_bytes()
    return AESGCM(key).decrypt(packet[:12], packet[12:], packet_context(sid, sender)).decode()


def endpoint(link, role, sid, key, text, hybrid_auth=None):
    with link:
        if hybrid_auth is not None and key is not None:
            from detection.hybrid import establish
            key = establish(link, role, sid, key, hybrid_auth)
        peer = "Bob" if role == "Alice" else "Alice"
        if key is not None and role == "Bob":
            print(f"Bob received: {receive_message(link, key, sid, peer)}", flush=True)
        try:
            send_message(link, key, sid, role, text)
        except PermissionError:
            print(f"{role}: SEND BLOCKED", flush=True)
            return
        if role == "Alice":
            print(f"Alice received: {receive_message(link, key, sid, peer)}", flush=True)


def exchange(sid, keys, message, reply, hybrid_auth=None):
    # Fresh endpoint processes for each round prevent reuse of old chat state.
    ctx = get_context("spawn")
    alice_key, bob_key = keys if keys is not None else (None, None)
    alice, bob = ctx.Pipe()
    workers = []
    try:
        for args in [(alice, "Alice", sid, alice_key, message),
                     (bob, "Bob", sid, bob_key, reply)]:
            worker = ctx.Process(target=endpoint, args=(*args, hybrid_auth))
            worker.start()
            workers.append(worker)
        alice.close()
        bob.close()
        for worker in workers:
            worker.join(25)
            if worker.exitcode != 0:
                raise RuntimeError("Chat endpoint failed")
    finally:
        alice.close()
        bob.close()
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
            worker.join()


def main():
    from backends.runners import get_runner
    from detection.session import SessionController
    from run_key_processing import bb84_round

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--message", default="Hello Bob")
    parser.add_argument("--reply", default="Received, Alice")
    parser.add_argument("--hybrid", action="store_true", help="Add authenticated ML-KEM-768 inside the endpoints")
    args = parser.parse_args()
    controller = SessionController()
    runner = get_runner("aer")
    psk = secrets.token_bytes(32)
    hybrid_auth = secrets.token_bytes(32) if args.hybrid else None
    for eve in (0, 1, 0):
        record, keys, error = bb84_round(controller, runner, eve, psk)
        print(f"Session {record['session_id']} | Eve={eve} | QBER={record['value']:.2%}"
              f" | {error or 'chat enabled'}", flush=True)
        exchange(record["session_id"], keys, args.message, args.reply, hybrid_auth)


if __name__ == "__main__":
    main()
