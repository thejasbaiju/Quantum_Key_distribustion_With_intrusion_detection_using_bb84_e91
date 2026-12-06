import pytest

from detection.session import SessionController
from detection.statistical import bb84_statistical_test, e91_statistical_test


def test_recovery_and_one_time_handoff():
    controller = SessionController()
    zeros = [0] * 512
    for bob, sample, verdict in [(zeros, 256, "SECURE"), ([1]*512, 256, "ABORT"),
                                 (zeros, 8, "INCONCLUSIVE"), (zeros, 256, "SECURE")]:
        sid = controller.start("BB84")
        result = bb84_statistical_test(zeros, bob, sample)
        record = controller.finish(sid, result)
        assert record["verdict"] == verdict
        if verdict == "SECURE":
            assert controller.take_for_key_processing(sid) == (zeros[:256], zeros[:256])
        else:
            assert record["action"] == "ABORT"
        with pytest.raises(PermissionError):
            controller.take_for_key_processing(sid)
        with pytest.raises(ValueError):
            controller.finish(sid, result)


def test_restart_invalidates_candidate_and_e91_has_no_key():
    controller = SessionController()
    old = controller.start("BB84")
    controller.finish(old, bb84_statistical_test([0]*512, [0]*512, 256))
    new = controller.start("E91")
    with pytest.raises(PermissionError):
        controller.take_for_key_processing(old)
    result = e91_statistical_test([0.7, -0.7, 0.7, 0.7], 4000)
    assert controller.finish(new, result)["action"] == "CHSH_PASSED"
    with pytest.raises(PermissionError):
        controller.take_for_key_processing(new)
