"""External simulated test set; keep the training data and tree settings fixed."""
from pathlib import Path
import pandas as pd
from sklearn.tree import DecisionTreeClassifier
from experiments.bb84_ml import FEATURES, SCENARIOS, simulate


def main():
    data=pd.read_csv("results/bb84_ml/sessions.csv")
    train=data[data.split=="train"]
    tree=DecisionTreeClassifier(max_depth=3,min_samples_leaf=12,random_state=42).fit(train[FEATURES],train.scenario)
    rows=[]
    for scenario in SCENARIOS:
        for noise in ([0,.04] if scenario in ("intercept_resend","breidbart") else [0]):
            for i in range(24):
                row=simulate(scenario,(.04,.09,.18)[i%3],1500000+len(rows),noise)
                row["extra_readout"]=noise
                rows.append(row)
    df=pd.DataFrame(rows)
    df["prediction"]=tree.predict(df[FEATURES])
    df["diagnosis"]=df.prediction.where(tree.predict_proba(df[FEATURES]).max(axis=1)>=.75,"unresolved")
    path=Path("results/reliability")
    path.mkdir(exist_ok=True,parents=True)
    df.to_csv(path/"ml_stress.csv",index=False)
    print(pd.crosstab([df.scenario,df.extra_readout],df.diagnosis))


if __name__=="__main__":
    main()
