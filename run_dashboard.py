"""Local Aer experiment console. Launch with python run_dashboard.py."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets

import pandas as pd
from sklearn.tree import DecisionTreeClassifier

from attacks.breidbart import run_breidbart_bb84
from backends.protocols import run_bb84_batched, run_e91_batched
from backends.runners import get_runner
from detection.basis_diagnostic import diagnose_basis_errors
from detection.postprocess import ProcessingAbort
from detection.session import SessionController
from detection.statistical import bb84_statistical_test, e91_statistical_test
from experiments.bb84_ml import FEATURES, NOISE, SCENARIOS
from run_chat import exchange

ROOT = Path(__file__).resolve().parent


class Console:
    def __init__(self):
        data = pd.read_csv(ROOT / "results/bb84_ml/sessions.csv")
        train = data[data.split == "train"]
        self.tree = DecisionTreeClassifier(max_depth=3, min_samples_leaf=12, random_state=42)
        self.tree.fit(train[FEATURES], train.scenario)
        self.controller = SessionController()
        self.psk = secrets.token_bytes(32)
        self.last = None

    def run(self, protocol, scenario, message):
        options = SCENARIOS if protocol == "BB84" else ["clean", "intercept_resend"]
        if protocol not in ("BB84", "E91") or scenario not in options:
            raise ValueError("Unsupported experiment")
        if not isinstance(message, str) or len(message) > 500:
            raise ValueError("Message limit is 500 characters")
        self.last = None
        sid = self.controller.start(protocol)
        runner = get_runner("aer", noise_model=NOISE[scenario](0.2) if scenario in NOISE else None)
        eve = float(scenario in ("intercept_resend", "breidbart"))
        if protocol == "E91":
            raw = run_e91_batched(4000, runner, eve)
            correlations = [raw[k] for k in ("E_ab","E_ab_prime","E_a_prime_b","E_a_prime_b_prime")]
            record = self.controller.finish(sid, e91_statistical_test(correlations, 4000))
            record.update(diagnosis="BB84 model only", explanation="E91 uses the CHSH test.",
                          chat="E91 correlation experiment")
        else:
            simulate = run_breidbart_bb84 if scenario == "breidbart" else run_bb84_batched
            raw = simulate(4096, runner, eve)
            det = bb84_statistical_test(raw["alice_key"], raw["bob_key"], 256)
            record = self.controller.finish(sid, det)
            bases = [raw["sifted_bases"][i] for i in det["check_indices"]]
            stats = diagnose_basis_errors(det["alice_check"], det["bob_check"], bases)
            z, x = stats["z_basis"], stats["x_basis"]
            row = pd.DataFrame([[det["qber"], z["qber"], x["qber"], z["bits"], x["bits"]]], columns=FEATURES)
            share = self.tree.predict_proba(row).max()
            diagnosis = self.tree.predict(row)[0] if share >= 0.75 else "unresolved"
            record.update(diagnosis=diagnosis, explanation=(
                f"Checked Z: {z['errors']}/{z['bits']} errors. Checked X: {x['errors']}/{x['bits']} errors. "
                f"Training examples in this leaf agreed {share:.0%} (75% needed)."))
            try:
                keys = self.controller.process_bb84(sid, self.psk, self.psk)
            except (ProcessingAbort, PermissionError) as exc:
                keys = None
                record["processing_reason"] = str(exc)
            exchange(sid, keys, message, "Received, Alice")
            record["chat"] = "Bob decrypted the message; Alice received his reply" if keys else "Both sends blocked"
        self.last = sid, scenario
        return record


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/archive":
            self.respond(200, self.server.archive)
        elif self.path == "/":
            self.respond(200, (ROOT / "dashboard.html").read_bytes(), "text/html; charset=utf-8")
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 8192 or self.headers.get_content_type() != "application/json":
                raise ValueError("Expected a JSON request")
            data = json.loads(self.rfile.read(size))
            console = self.server.console
            if self.path == "/room-key":
                import os
                token = os.environ.get("QKD_INTERNAL_TOKEN")
                if not token or not secrets.compare_digest(self.headers.get("Authorization",""), token):
                    self.send_error(403)
                    return
                from run_key_processing import bb84_round
                record, keys, error = bb84_round(SessionController(), get_runner("aer"), int(data["attack"]), console.psk)
                result = {"id": record["session_id"], "qber": record["value"],
                          "key": keys[0].hex() if keys else None, "reason": error or record["reason"]}
            elif self.path == "/run":
                result = console.run(data["protocol"], data["scenario"], data.get("message", "Hello Bob"))
            elif self.path == "/reveal" and console.last and data["id"] == console.last[0]:
                result = {"scenario": console.last[1]}
            else:
                raise ValueError("Unknown session or request")
            self.respond(200, json.dumps(result).encode())
        except (KeyError, ValueError, TypeError) as exc:
            self.respond(400, json.dumps({"error": str(exc)}).encode())
        except Exception:
            self.log_error("Experiment failed")
            self.respond(500, b'{"error":"Experiment failed. Run a fresh session."}')


if __name__ == "__main__":
    import sys
    import os
    if "--api" not in sys.argv:
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tls:
            if "--lan" in sys.argv:
                from detection.lan_certificate import create_certificate
                create_certificate(tls)
            sys.exit(subprocess.call(["node", "server.js", *sys.argv[1:]], cwd=ROOT / "web",
                                     env={**os.environ, "QKD_PYTHON": sys.executable, "QKD_TLS_DIR": tls}))
    data = pd.read_csv(ROOT / "results/hardware_comparison.csv").drop_duplicates()
    required = ["protocol", "metric", "measured_value", "lower_bound", "upper_bound", "backend",
                "eve_probability", "qubits_or_shots", "operational_decision", "date"]
    if data[required].isna().any().any() or not (
        (data.lower_bound <= data.measured_value) & (data.measured_value <= data.upper_bound)
    ).all():
        raise ValueError("Invalid hardware comparison data")
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.archive = data.to_json(orient="records").encode()
        server.console = Console()
        print(f"API {server.server_port}", flush=True)
        server.serve_forever()
