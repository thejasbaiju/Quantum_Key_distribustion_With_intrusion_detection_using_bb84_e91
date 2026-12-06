"""Paired comparison: same BB84 session and disclosed ordering for both policies."""
import random
from pathlib import Path
import pandas as pd
from backends.protocols import run_bb84_batched
from backends.runners import get_runner
from detection.statistical import adaptive_bb84
from noise.noise_models import readout_error_noise
from seeding import seed_all


def main():
    rows=[]
    for noise,p in [(0,0),(.05,0),(0,.44),(0,.5),(0,1),(.05,.5)]:
        runner=get_runner("aer",noise_model=readout_error_noise(noise) if noise else None)
        for i in range(30):
            seed=1300000+len(rows)
            seed_all(seed)
            raw=run_bb84_batched(4096,runner,p)
            order=random.Random(seed+1).sample(range(raw["key_length"]),raw["key_length"])
            a,b=([raw[key][j] for j in order] for key in ("alice_key","bob_key"))
            # Identical random permutation was drawn above; use its prefixes.
            class Prefix:
                def sample(self, population, k):
                    return list(range(k))
            for policy,looks in [("fixed512",(512,)),("fixed1024",(1024,)),("adaptive",(256,512,1024))]:
                d=adaptive_bb84(a,b,looks=looks,rng=Prefix())
                rows.append(dict(seed=seed,noise=noise,interception=p,policy=policy,verdict=d["decision"],
                                 disclosed=d["sample_size"],remaining=d["remaining_key_length"],
                                 lower=d["lower_bound"],upper=d["upper_bound"]))
    folder=Path("results/reliability")
    folder.mkdir(exist_ok=True,parents=True)
    df=pd.DataFrame(rows)
    df.to_csv(folder/"adaptive.csv",index=False)
    print(pd.crosstab(df.policy,df.verdict))
    print(df.groupby("policy").disclosed.mean())


if __name__=="__main__":
    main()
