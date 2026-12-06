"""Generate independent Aer sessions and evaluate an explainable BB84 baseline."""

from pathlib import Path

import pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text

from attacks.breidbart import run_breidbart_bb84
from backends.protocols import run_bb84_batched
from backends.runners import get_runner
from detection.basis_diagnostic import diagnose_basis_errors
from detection.statistical import bb84_statistical_test
from noise.noise_models import bit_flip_noise, phase_flip_noise, readout_error_noise
from seeding import seed_all


FEATURES = ["qber", "z_qber", "x_qber", "z_count", "x_count"]
NOISE = {"bit_flip": bit_flip_noise, "phase_flip": phase_flip_noise,
         "readout": readout_error_noise}
SCENARIOS = ["clean", *NOISE, "intercept_resend", "breidbart"]


def simulate(scenario, level, seed, extra_readout=0):
    seed_all(seed)
    # Match expected aggregate disturbance across causes at each level.
    noise_p = level if scenario == "readout" else 2 * level
    model = NOISE[scenario](noise_p) if scenario in NOISE else None
    if extra_readout:
        if scenario not in ("intercept_resend", "breidbart"):
            raise ValueError("Mixed readout evaluation expects an attack")
        model = readout_error_noise(extra_readout)
    runner = get_runner("aer", noise_model=model)
    attack = 4 * level if scenario in ("intercept_resend", "breidbart") else 0
    protocol = run_breidbart_bb84 if scenario == "breidbart" else run_bb84_batched
    raw = protocol(1600, runner, attack)
    result = bb84_statistical_test(raw["alice_key"], raw["bob_key"], 256)
    bases = [raw["sifted_bases"][i] for i in result["check_indices"]]
    basis = diagnose_basis_errors(result["alice_check"], result["bob_check"], bases)
    return dict(scenario=scenario, seed=seed, expected_qber=level if scenario != "clean" else 0,
                qber=result["qber"], z_qber=basis["z_basis"]["qber"],
                x_qber=basis["x_basis"]["qber"], z_count=basis["z_basis"]["bits"],
                x_count=basis["x_basis"]["bits"], verdict=result["decision"],
                action=result["operational_decision"])


def main():
    directory = Path("results/bb84_ml")
    directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, scenario in enumerate(SCENARIOS):
        for j in range(40):
            level = (0.025, 0.075, 0.15, 0.25)[j % 4]
            row = simulate(scenario, level, 40700 + 40 * i + j)
            row["split"] = "train" if j < 28 else "test"
            rows.append(row)
    data = pd.DataFrame(rows)
    data.to_csv(directory / "sessions.csv", index=False)
    train = data[data.split == "train"]
    test = data[data.split == "test"].copy()
    tree = DecisionTreeClassifier(max_depth=3, min_samples_leaf=12, random_state=42)
    tree.fit(train[FEATURES], train.scenario)
    test["prediction"] = tree.predict(test[FEATURES])
    # Training-leaf majority share is a heuristic, not a calibrated probability.
    test["leaf_share"] = tree.predict_proba(test[FEATURES]).max(axis=1)
    resolved = test.leaf_share >= 0.75
    test["diagnosis"] = test.prediction.where(resolved, "unresolved")
    test.to_csv(directory / "held_out.csv", index=False)
    confusion = pd.crosstab(test.scenario, test.diagnosis)
    confusion.to_csv(directory / "confusion.csv")
    rules = export_text(tree, feature_names=FEATURES, decimals=5)
    (directory / "tree.txt").write_text(rules, encoding="utf-8")
    print(confusion.to_string())
    print(f"Raw exact-scenario accuracy: {(test.prediction == test.scenario).sum()}/{len(test)}")
    print(f"Resolved: {resolved.sum()}/{len(test)}; correct among resolved: "
          f"{(test.loc[resolved,'diagnosis'] == test.loc[resolved,'scenario']).sum()}/{resolved.sum()}")
    print(pd.crosstab(test.scenario, test.verdict).to_string())


if __name__ == "__main__":
    main()
