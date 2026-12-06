"""Repeatable detector benchmark. Only simulated backends are selectable."""
import argparse
from pathlib import Path

import pandas as pd
from attacks.breidbart import run_breidbart_bb84
from backends.protocols import run_bb84_batched, run_e91_batched
from backends.runners import get_runner
from detection.statistical import bb84_statistical_test, e91_statistical_test
from noise.noise_models import readout_error_noise
from seeding import seed_all


def collect(backend, repeats, sweep):
    rows = []
    levels = [0, .25, .4, .44, .5, .58, .6, .75, 1] if sweep else [0, .5, 1]
    noises = [0, .05] if backend == "aer" else [0]
    for noise in noises:
        runner = get_runner(backend, noise_model=readout_error_noise(noise) if noise else None)
        for p in levels:
            for protocol in ("BB84", "E91"):
                attacks = ["random", "breidbart"] if sweep and protocol == "BB84" and p else ["random"]
                for attack in attacks:
                    for _ in range(repeats):
                        seed = 800000 + len(rows) + 100000 * (backend != "aer") + 200000 * sweep
                        seed_all(seed)
                        if protocol == "BB84":
                            simulate = run_breidbart_bb84 if attack == "breidbart" else run_bb84_batched
                            raw = simulate(4096, runner, p)
                            d = bb84_statistical_test(raw["alice_key"], raw["bob_key"], 512)
                            value = d["qber"]
                        else:
                            raw = run_e91_batched(4000, runner, p)
                            d = e91_statistical_test([raw[k] for k in ("E_ab","E_ab_prime","E_a_prime_b","E_a_prime_b_prime")],4000)
                            value = d["chsh"]
                        rows.append(dict(backend=backend,protocol=protocol,attack=attack if p else "none",
                                         interception=p,added_readout=noise,seed=seed,value=value,
                                         transmitted=4096 if protocol=="BB84" else None,
                                         check_bits=512 if protocol=="BB84" else None,
                                         shots_per_setting=4000 if protocol=="E91" else None,
                                         alpha=d["alpha"],method=d["bound_method"],lower=d["lower_bound"],
                                         upper=d["upper_bound"],verdict=d["decision"],action=d["operational_decision"]))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["aer","fake_fez"], default="aer")
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--sweep", action="store_true")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    data = collect(args.backend,args.repeats,args.sweep)
    folder = Path("results/reliability")
    folder.mkdir(exist_ok=True,parents=True)
    prefix = args.backend + ("_sweep" if args.sweep else "_baseline")
    data.to_csv(folder/(prefix+".csv"),index=False)
    groups = ["backend","protocol","attack","added_readout","interception"]
    summary = data.groupby(groups+["verdict"]).size().unstack(fill_value=0)
    summary.to_csv(folder/(prefix+"_counts.csv"))
    if args.sweep:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1,2,figsize=(11,4))
        for ax,protocol in zip(axes,["BB84","E91"]):
            subset=data[data.protocol==protocol]
            for (noise,attack),group in subset[subset.interception>0].groupby(["added_readout","attack"]):
                values=pd.concat([subset[(subset.added_readout==noise)&(subset.interception==0)],group])
                means=values.groupby("interception").value.mean()
                ax.plot(means.index,means.values,marker=".",label=f"{attack}, readout {noise:g}")
            ax.axhline(.11 if protocol=="BB84" else 2,color="gray",linestyle="--")
            ax.set(xlabel="Intercepted fraction",ylabel="QBER" if protocol=="BB84" else "CHSH S",title=protocol)
            ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(folder/(prefix+".png"),dpi=160)
        plt.close(fig)
    print(f"Saved {len(data)} sessions: {prefix}",flush=True)


if __name__=="__main__":
    main()
