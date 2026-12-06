"""Local authenticated BB84 processing demo. Only public status is printed."""

import secrets

from backends.protocols import run_bb84_batched
from backends.runners import get_runner
from detection.postprocess import ProcessingAbort
from detection.session import SessionController
from detection.statistical import bb84_statistical_test


def bb84_round(controller, runner, eve, psk):
    sid = controller.start("BB84")
    raw = run_bb84_batched(4096, runner, eve)
    detector = bb84_statistical_test(raw["alice_key"], raw["bob_key"], 512)
    record = controller.finish(sid, detector)
    try:
        keys = controller.process_bb84(sid, psk, psk)
    except (ProcessingAbort, PermissionError) as error:
        return record, None, str(error)
    return record, keys, ""


def main():
    controller = SessionController()
    runner = get_runner("aer")
    # Model an authentication secret provisioned to both endpoints beforehand.
    psk = secrets.token_bytes(32)
    for eve in (0, 1, 0):
        record, keys, error = bb84_round(controller, runner, eve, psk)
        print(f"Session {record['session_id']} | Eve={eve} | QBER={record['value']:.2%}", end=" | ")
        if keys is None:
            print(f"ABORT | {error}")
            continue
        alice, bob = keys
        print(f"Processed {len(alice)*8} bits per endpoint | match={alice == bob}")


if __name__ == "__main__":
    main()
