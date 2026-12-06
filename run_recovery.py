"""Run the local Phase 2 clean / intercept / recovery demo on Aer."""

import json

from backends.protocols import run_bb84_batched, run_e91_batched
from backends.runners import get_runner
from detection.session import SessionController
from detection.statistical import bb84_statistical_test, e91_statistical_test
from seeding import seed_all


def session_records():
    """Yield public detector records for the repeatable recovery sequence."""
    seed_all(1234)
    runner = get_runner("aer")
    controller = SessionController()
    for protocol in ("BB84", "E91"):
        for interception in (0, 1, 0):
            session_id = controller.start(protocol)
            if protocol == "BB84":
                raw = run_bb84_batched(2000, runner, interception)
                detector = bb84_statistical_test(
                    raw["alice_key"], raw["bob_key"], min(256, raw["key_length"])
                )
            else:
                raw = run_e91_batched(4000, runner, interception)
                correlations = [raw[key] for key in
                                ("E_ab", "E_ab_prime", "E_a_prime_b", "E_a_prime_b_prime")]
                detector = e91_statistical_test(correlations, 4000)
            record = controller.finish(session_id, detector)
            del raw, detector
            yield record


def main():
    for record in session_records():
        print(json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
