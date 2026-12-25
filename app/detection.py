import random
import time
import resource
from sklearn.metrics import roc_curve, precision_recall_curve, roc_auc_score, average_precision_score
from xgboost import DMatrix
from statistics import mean, pstdev

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

from .lab import CASES, DEVICES, fixture
from .signatures import signature, TECHNIQUES


def features(f):
    return [f.rate, mean(f.sizes), pstdev(f.sizes), min(f.sizes), max(f.sizes),
            int(f.proto == "TCP"), int(f.proto == "UDP"), int(f.proto == "ARP"), 0, 0]


def metrics(truth, predictions):
    y, p = np.array(truth, dtype=bool), np.array(predictions, dtype=bool)
    tp, fp, tn, fn = [int(x.sum()) for x in (y & p, ~y & p, ~y & ~p, y & ~p)]
    return dict(TP=tp, FP=fp, TN=tn, FN=fn, precision=tp/max(1, tp+fp),
                recall=tp/max(1, tp+fn), F1=2*tp/max(1, 2*tp+fp+fn), FPR=fp/max(1, fp+tn))


class Engine:
    def __init__(self):
        df = pd.read_csv("data/cic.csv").dropna().drop_duplicates()
        labels = df.pop("Label")
        train, test, a, b = train_test_split(df.to_numpy(), labels, stratify=labels != "BENIGN",
                                              test_size=.25, random_state=471)
        y = (a != "BENIGN").astype(int)
        self.models = {
            "RF": RandomForestClassifier(n_estimators=60, random_state=471, n_jobs=1,
                                         class_weight="balanced"),
            "XGB": XGBClassifier(n_estimators=65, max_depth=5, n_jobs=1, random_state=471,
                                 scale_pos_weight=(1-y.mean())/y.mean())
        }
        self.public = {}
        for name, model in self.models.items():
            model.fit(train, y)
            pred = model.predict(test)
            self.public[name] = {"All": metrics(b != "BENIGN", pred)}
            for label in sorted(set(b)-{"BENIGN"}):
                mask = b.isin(["BENIGN", label])
                self.public[name][label] = metrics(b[mask] != "BENIGN", pred[mask])
        scores=np.minimum(*(m.predict_proba(test)[:,1] for m in self.models.values()))
        truth=b!="BENIGN"
        def points(x,y,*_):
            return [[float(x[i]),float(y[i])] for i in np.linspace(0,len(x)-1,min(180,len(x)),dtype=int)]
        precision,recall,_=precision_recall_curve(truth,scores)
        self.analysis=dict(auc=float(roc_auc_score(truth,scores)),ap=float(average_precision_score(truth,scores)),
            roc=points(*roc_curve(truth,scores)),pr=points(recall,precision),
            thresholds={str(t):metrics(truth,scores>=t/100) for t in (50,65,75,85,90,95)})
        # Additional family holdout. Fit independent clones without any ICMP flood rows.
        from sklearn.base import clone
        hold="DDOS-ICMP_FLOOD"
        fit=(a!=hold).to_numpy()
        check=b.isin([hold,"BENIGN"]).to_numpy()
        extra=[clone(model).fit(train[fit],y[fit]).predict_proba(test[check])[:,1] for model in self.models.values()]
        self.analysis["family"]=metrics(truth[check],np.minimum(*extra)>=.85)
        self.columns=list(df.columns)
        rng = random.Random(471)
        self.reference = {d: [fixture(d, rng=rng).rate for _ in range(40)] for d in DEVICES}

    def detect(self, flow, history, repeated=False):
        rule = signature(flow)
        x = np.array([features(flow)])
        rf, xgb = [float(model.predict_proba(x)[0, 1]) for model in self.models.values()]
        z = abs(flow.rate - mean(history)) / max(.1, pstdev(history))
        ml = min(rf, xgb) >= .85
        # Confirm moderate, otherwise clean upward bursts before alerting.
        baseline = mean(history)
        pending = (z >= 4 and baseline < flow.rate < 2*baseline and not repeated
                   and not rule and not ml and flow.ports == 1 and not flow.failures
                   and not flow.denied and not flow.binding_changed and flow.proto == "TCP")
        behavior = z >= 4 and not pending
        triggered = bool(rule or behavior or ml)
        severity = ("High" if rule and (behavior or ml) else "Medium" if rule or behavior
                    else "Low" if ml else "Normal")
        return dict(rule=rule, technique=TECHNIQUES.get(rule, "Unmapped"), RF=rf, XGB=xgb,
                    ML=ml, pending=pending, behavior=behavior, deviation=round(z, 2), hybrid=triggered,
                    severity=severity)

    def explain_tree(self,f):
        values=self.models["XGB"].get_booster().predict(DMatrix(np.array([features(f)]),nthread=1),pred_contribs=True)[0]
        return dict(base=float(values[-1]),effects=dict(zip(self.columns,map(float,values[:-1]))))

    def evaluate(self):
        rng = random.Random(720)
        rows = []
        delays=[]
        cpu=time.process_time()
        start=time.perf_counter()
        for case in ["Normal", *CASES]:
            for i in range(48 if case == "Normal" else 12):
                d = list(DEVICES)[i%3] if case == "Normal" else CASES[case][0]
                f = fixture(d, case, rng)
                if case == "Normal" and i % 16 == 0:
                    f.rate *= 1.65  # Legitimate short bursts in the test set.
                tick=time.perf_counter()
                result = self.detect(f, self.reference[d])
                delays.append((time.perf_counter()-tick)*1000)
                result["rule + ML"]=bool(result["rule"] or result["ML"])
                result["rule + behavior"]=bool(result["rule"] or result["behavior"])
                result["behavior + ML"]=result["behavior"] or result["ML"]
                rows.append((case, result))
        elapsed=time.perf_counter()-start
        bench=dict(p50=float(np.median(delays)),p95=float(np.percentile(delays,95)),rate=len(rows)/elapsed,
                   cpu=(time.process_time()-cpu)/elapsed*100,peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
        out = {}
        for case in ["All", *CASES]:
            selected = [(c != "Normal", r) for c, r in rows if case == "All" or c in (case, "Normal")]
            out[case] = {method: metrics([y for y, _ in selected],
                         [r[method] >= .85 if method in ("RF","XGB") else bool(r[method])
                          for _, r in selected])
                         for method in ("rule", "RF", "XGB", "ML", "behavior", "hybrid","rule + ML","rule + behavior","behavior + ML")}
        return dict(lab=out, CICIoT2023=self.public,analysis=self.analysis,bench=bench)
