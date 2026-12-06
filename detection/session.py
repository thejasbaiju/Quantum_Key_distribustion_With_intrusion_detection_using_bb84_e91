"""Single-process session lifecycle for the Phase 2 demonstration."""

from uuid import uuid4

from detection.statistical import SECURE


class SessionController:
    def __init__(self):
        self._active = None
        self._protocol = None
        self._pending = False
        self._candidate = None

    def start(self, protocol):
        if protocol not in ("BB84", "E91"):
            raise ValueError("Unsupported protocol")
        self._candidate = None
        self._active = uuid4().hex
        self._protocol = protocol
        self._pending = True
        return self._active

    def finish(self, session_id, result):
        if session_id != self._active or not self._pending:
            raise ValueError("Stale or completed session")
        self._pending = False
        if result["protocol"] != self._protocol:
            raise ValueError("Detector protocol does not match session")

        action = "ABORT"
        bb84 = self._protocol == "BB84"
        if result["operational_decision"] == result["decision"] == SECURE:
            if bb84:
                self._qber_upper = result["upper_bound"]
                self._candidate = (result["alice_remaining"], result["bob_remaining"])
                action = "KEY_PROCESSING"
            else:
                action = "CHSH_PASSED"

        return {
            "session_id": session_id, "protocol": self._protocol,
            "metric": "QBER" if bb84 else "CHSH",
            "value": result["qber" if bb84 else "chsh"],
            "lower": result["lower_bound"], "upper": result["upper_bound"],
            "threshold": result["threshold" if bb84 else "classical_limit"],
            "alpha": result["alpha"], "verdict": result["decision"],
            "reason": result["reason"], "action": action,
        }

    def take_for_key_processing(self, session_id):
        if session_id != self._active or self._candidate is None:
            raise PermissionError("No candidate available for this session")
        candidate = self._candidate
        self._candidate = None
        return candidate

    def process_bb84(self, session_id, alice_psk, bob_psk):
        """Consume an accepted session once, including on processing failure."""
        from detection.postprocess import process_pair

        alice, bob = self.take_for_key_processing(session_id)
        return process_pair(session_id, alice, bob, self._qber_upper, alice_psk, bob_psk)
