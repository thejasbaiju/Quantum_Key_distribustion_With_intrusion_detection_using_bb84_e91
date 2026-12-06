from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pipe
import secrets

import pytest

from detection.hybrid import _receive, _send, establish
from detection.statistical import adaptive_bb84, e91_statistical_test


def test_adaptive_disclosures_and_both_chsh_signs():
    bits = [0]*1600
    d = adaptive_bb84(bits,bits)
    assert d["decision"] == "SECURE" and d["sample_size"] == 512
    assert len(set(d["check_indices"])) + d["remaining_key_length"] == len(bits)
    for sign in (-1,1):
        v=.70*sign
        assert e91_statistical_test([v,-v,v,v],4000)["decision"]=="SECURE"
        assert e91_statistical_test([.5*sign,-.5*sign,.5*sign,.5*sign],4000)["decision"]=="INCONCLUSIVE"


def test_hybrid_endpoints_and_rekey():
    qkd, auth = secrets.token_bytes(16), secrets.token_bytes(32)
    sessions=[]
    for _ in range(2):
        sid=secrets.token_hex(16)
        a,b=Pipe()
        with a,b,ThreadPoolExecutor(2) as pool:
            alice=pool.submit(establish,a,"Alice",sid,qkd,auth)
            bob=pool.submit(establish,b,"Bob",sid,qkd,auth)
            assert alice.result()==bob.result()
            sessions.append(alice.result())
    assert sessions[0]!=sessions[1]


def test_hybrid_denies_missing_qkd_and_bad_auth():
    a,b=Pipe()
    with a,b:
        with pytest.raises(PermissionError):
            establish(a,"Bob","00"*16,None,b"a"*32)
        _send(a,b"a"*32,b"session",b"offer")
        with pytest.raises(PermissionError):
            _receive(b,b"b"*32,b"session")
