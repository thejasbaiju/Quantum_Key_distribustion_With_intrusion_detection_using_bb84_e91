"""Three-process LAN demonstration of public QKD detector verdicts."""

import argparse
from contextlib import ExitStack
import json
import socket
import sys


def send(stream, message):
    stream.write(json.dumps(message).encode() + b"\n")
    stream.flush()


def receive(stream):
    line = stream.readline(8193)
    if not line.endswith(b"\n") or len(line) > 8192:
        raise ConnectionError("Peer disconnected or sent an incomplete message")
    message = json.loads(line)
    if not isinstance(message, dict):
        raise ValueError("Expected a message object")
    return message


def channel(listener, records):
    with ExitStack() as stack:
        peers = {}
        while len(peers) < 2:
            conn, _ = listener.accept()
            stack.enter_context(conn)
            conn.settimeout(120)
            stream = stack.enter_context(conn.makefile("rwb"))
            role = receive(stream).get("role")
            if role not in ("alice", "bob") or role in peers:
                raise ValueError("Expected one Alice and one Bob")
            peers[role] = stream
            print(f"{role} connected", flush=True)
        for record in records:
            for stream in peers.values():
                send(stream, {"record": record})
            for stream in peers.values():
                if receive(stream) != {"ack": record["session_id"]}:
                    raise ValueError("Unexpected session acknowledgement")
            print(f"Both received {record['session_id']} {record['action']}", flush=True)
        for stream in peers.values():
            send(stream, {"done": True})


def endpoint(role, host, port):
    with socket.create_connection((host, port), timeout=120) as conn, conn.makefile("rwb") as stream:
        send(stream, {"role": role})
        while True:
            message = receive(stream)
            if message == {"done": True}:
                return
            record = message["record"]
            print(json.dumps(record), flush=True)
            send(stream, {"ack": record["session_id"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("channel", "alice", "bob"))
    parser.add_argument("--host", default="127.0.0.1", help="Channel bind address or endpoint destination")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        if args.role == "channel":
            from run_recovery import session_records
            with socket.create_server((args.host, args.port)) as listener:
                listener.settimeout(120)
                print(f"Waiting for Alice and Bob on {listener.getsockname()}", flush=True)
                channel(listener, session_records())
        else:
            endpoint(args.role, args.host, args.port)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Network demo stopped: {error}")


if __name__ == "__main__":
    main()
