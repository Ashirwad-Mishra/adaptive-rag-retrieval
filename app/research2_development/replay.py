"""Controlled replay, resource-constrained oracle and development-only selection."""

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
import json
from math import log1p
from pathlib import Path
import sqlite3
from statistics import mean
from time import perf_counter
from types import MappingProxyType

import numpy as np

from app.research2_benchmarks.integrity import digest as file_digest
from app.research2_benchmarks.windows_memory import process_memory
from app.research2_controller.budget import BlockBudget, DIRECT, FOLLOWUPS
from app.research2_controller.policy import (Decision, Example, FEATURES, QUERY_FEATURES,
                                             Policy, Settings, initialize)
from app.research2_controller.run import canonical, digest
from app.research2_controller.simulation import (FeedbackConfig, FeedbackQueue, draw,
                                                  simulated_service, workload)

from .collect import CALLS, DATA, DESIGN, PLANS

SEEDS = (11, 23, 37)
SCENARIOS = ("stationary", "abrupt", "gradual", "cost", "combined")
METHODS = ("fixed-dense", "fixed-bm25", "fixed-hybrid", "query-ridge", "frozen",
           "linucb", "discounted-linucb", "proposed")


@dataclass(frozen=True)
class Profile:
    cap: int = 512
    quota: int = 50
    depth: int = 15


@dataclass(frozen=True)
class Spec:
    policy: str = "proposed"
    alpha: float = .15
    gamma: float = .95
    epsilon: float = .05
    novel: float = 0
    cost: float = 0
    normalization: str = "standard"
    use_probe: bool = True
    feedback: str = "stress"
    updates: bool = True


PROFILES = {
    "512-q50": Profile(),
    "384-q25": Profile(384,25),
    "640-q75": Profile(640,75),
    "384-q50": Profile(384,50),
    "640-q50": Profile(640,50),
    "512-q25": Profile(512,25),
    "512-q75": Profile(512,75),
}
BASE = Spec()
GRID = {
    "reference": BASE,
    "gamma-085": replace(BASE,gamma=.85),
    "gamma-1": replace(BASE,gamma=1),
    "alpha-005": replace(BASE,alpha=.05),
    "alpha-030": replace(BASE,alpha=.30),
    "epsilon-010": replace(BASE,epsilon=.10),
    "novelty": replace(BASE,novel=.25),
    "cost-reward": replace(BASE,cost=.05),
    "raw": replace(BASE,normalization="raw"),
    "standard-clipped": replace(BASE,normalization="clipped"),
}


def load(root, cohort):
    p = root/f"{cohort}.sqlite3"
    with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        plan=json.loads(db.execute("SELECT payload FROM plan").fetchone()[0])
        rows={i:json.loads(x) for i,x in db.execute("SELECT id,payload FROM observations ORDER BY id")}
    if len(rows)!=plan["count"] or len({r["doc"] for r in rows.values()})!=len(rows):
        raise ValueError("Observation store is incomplete or documents repeat")
    if plan["partition"]!=cohort or plan["design"]!=file_digest(DESIGN):
        raise ValueError("Observation inputs do not match the phase lock")
    return plan,rows


def raw(row, extras, service, use_probe):
    scores=row["probe_scores"]
    top=scores[0] if scores else 0
    margin=scores[0]-scores[1] if len(scores)>1 else 0
    avg=mean(scores) if scores else 0
    def safe(x):
        return float(np.sign(x)*log1p(abs(x)))
    values=(len(scores),int(not scores),safe(top),safe(margin),safe(avg),
            row["probe_distinct"]/max(1,len(scores)))
    return (*row["query_features"],*(values if use_probe else (0,)*6),extras,service["dense"])


def row_action(row, action, profile):
    key = "e10" if action=="E" and profile.depth==10 else action
    entry=row["actions"][key]
    return entry,entry["packed"][str(profile.cap)]


def reward(entry, metrics, spec, direct=False):
    if metrics["complete"] is None:
        return None
    novelty=metrics["novel_direct" if direct else "novel"]
    grade=(metrics["complete"]+spec.novel*novelty-spec.cost*(entry["starts"]-1))/(1+spec.novel)
    return max(0.0,min(1.0,grade))


def train_initial(rows, profile, spec, direct):
    examples=[]
    for row in rows:
        for arm in DIRECT if direct else FOLLOWUPS:
            entry,metrics=row_action(row,arm,profile)
            if direct:
                target=metrics["mrr5"]
                values=tuple(row["query_features"])
            else:
                target=reward(entry,metrics,spec)
                values=raw(row,1.0,{"dense":1.0},spec.use_probe)
            if target is not None:
                examples.append(Example("train",arm,values,target))
    size=len(QUERY_FEATURES if direct else FEATURES)
    result=initialize(examples,tuple(DIRECT if direct else FOLLOWUPS),size,prior=0.0 if direct else .5,
                      free_intercept=direct)
    if direct or spec.normalization == "standard":
        return result
    # Fit weights in precisely the feature space the replay will use.
    x = np.asarray([e.values for e in examples])
    if spec.normalization == "clipped":
        x = np.clip((x - result.means) / result.scales, -3, 3)
    reg=np.eye(size)*10
    anchor=np.zeros(size)
    anchor[0]=.5
    original={}
    for arm in FOLLOWUPS:
        indices=[i for i,e in enumerate(examples) if e.action==arm]
        z=x[indices]
        y=np.array([examples[i].target for i in indices])
        original[arm]=tuple(np.linalg.solve(reg+z.T@z,reg@anchor+z.T@y))
    if spec.normalization == "raw":
        return replace(result,means=(0.,)*size,scales=(1.,)*size,weights=original)
    return replace(result,weights=original)


def scaled(initial, values, mode):
    x=initial.transform(values)
    if mode=="clipped":
        x=np.clip(x,-3,3)
    return x


def cutoff(scenario, n):
    return {"abrupt":n//2,"gradual":n//2,"cost":n//3,"combined":n//2}.get(scenario)


def receipt_config(spec, scenario):
    if spec.feedback=="immediate":
        return FeedbackConfig(0,0,.75,.10)
    if spec.feedback=="clean":
        return FeedbackConfig(0,0,1,0)
    if spec.feedback=="delay-only":
        return FeedbackConfig(4,8,1,0)
    if spec.feedback=="missing-only":
        return FeedbackConfig(0,0,.75,0)
    if spec.feedback=="noise-only":
        return FeedbackConfig(0,0,1,.10)
    return FeedbackConfig(0,0,1,0) if scenario=="stationary" else FeedbackConfig(4,8,.75,.10)


def quotas(length, profile):
    # One block per short stream. Optional credit pricing and reservation apply equally.
    return BlockBudget.begin(length,100,profile.quota)


def admission(block, profile, direct):
    actions = DIRECT if direct else FOLLOWUPS
    admitted = []
    for action in actions:
        name = "e10" if action == "E" and profile.depth == 10 else action
        plan = PLANS[name]
        if (len(plan) <= 3 and sum(CALLS[i][1] for i in plan) <= 25
                and block.permits(plan, False)):
            admitted.append(action)
    return tuple(admitted)


def oracle(rows, profile):
    """One optimal matched plan per arrival with a common finite block."""
    budget=quotas(len(rows),profile).extra_limit
    def outcome(row, action):
        e, m = row_action(row,action,profile)
        return e["starts"]-1, (m["complete"] or 0)
    @lru_cache(None)
    def opt(position, left):
        if position==len(rows):
            return 0, 0, ()
        choices=[]
        for action in FOLLOWUPS:
            debit,value=outcome(rows[position],action)
            if debit<=left:
                future, spend, suffix=opt(position+1,left-debit)
                choices.append((value+future,-debit+spend,(action,*suffix)))
        return max(choices,key=lambda option:(option[0],option[1],-tuple(FOLLOWUPS).index(option[2][0])))
    value,_,chosen=opt(0,budget)
    return value,tuple(row_action(row,a,profile)[1]["complete"] for row,a in zip(rows,chosen,strict=True))


def replay(rows, order, method, profile, spec, init, scenario, seed, best):
    settings=Settings(method,alpha=spec.alpha,gamma=spec.gamma,epsilon=spec.epsilon)
    policy=Policy(settings,init)
    queue=FeedbackQueue()
    decisions={}
    block=quotas(len(order),profile)
    service={"bm25":.3,"dense":1.}
    results=[]
    feedback=receipt_config(spec,scenario)
    for time,item in enumerate(order,1):
        row=rows[item]
        policy.advance(time)
        block.open()
        applied=0
        for event in queue.deliver(time):
            if spec.updates:
                applied += policy.update(event,decisions[event.origin])
        actions=admission(block,profile,settings.direct)
        # Before shared dispatch, one current slot is included in remaining. Snapshot
        # exactly the optional availability that would be visible after the base probe.
        extras=block.extras-1
        values=tuple(row["query_features"]) if settings.direct else raw(
            row,extras/max(1,block.extra_limit),service,spec.use_probe)
        x=scaled(init,values,"standard" if settings.direct else spec.normalization)
        view=replace(block.view(),spent=block.extra_limit-extras,extras=extras)
        choice=policy.choose(x,actions,view,MappingProxyType(service),
                             uniform=draw(seed,scenario,"explore",item))
        decision=Decision(time,choice.action,tuple(x))
        decisions[time]=decision
        # Dispatch only the chosen trace. Oracle and feasibility diagnostics stay evaluator-side.
        entry,metrics=row_action(row,choice.action,profile)
        for idx in entry["call_indices"]:
            block.debit()
            backend=row["calls"][idx]["backend"]
            service[backend]=simulated_service(backend,time,len(order),scenario)
        grade=reward(entry,metrics,spec,settings.direct)
        status,due=queue.enqueue(origin=time,action=choice.action,item=item,grade=grade,cfg=feedback,seed=seed)
        local_best=max((row_action(row,a,profile)[1]["complete"] or 0 for a in actions),default=0)
        oracle_grade=best[time-1]
        results.append(dict(item=item,doc=row["doc"],time=time, action=choice.action,
                            probability=choice.probability,available=list(actions),stratum=row["stratum"],
                            complete=metrics["complete"],partial=metrics["partial"],
                            recall5=metrics["recall5"],mrr5=metrics["mrr5"],ndcg5=metrics["ndcg5"],
                            oracle=oracle_grade if not settings.direct else None,
                            realized_opportunity_loss=local_best-metrics["complete"]
                            if metrics["complete"] is not None else None,
                            reward=grade,feedback_status=status,feedback_due=due,updates=int(applied),
                            starts=entry["starts"],rows=entry["rows"],tokens=metrics["tokens"],
                            optional_remaining=block.extras,
                            violation=int(entry["starts"]>3 or entry["rows"]>25 or metrics["tokens"]>profile.cap
                                          or block.extras<0)))
    return results


def mean_valid(seq):
    values=[v for v in seq if v is not None]
    return mean(values) if values else None


def metrics(rows):
    out={k:mean_valid(r[k] for r in rows) for k in
         ("complete","partial","recall5","mrr5","ndcg5","starts","rows","tokens")}
    out["eligible"]=sum(r["complete"] is not None for r in rows)
    out["reward_sum"]=sum(r["reward"] or 0.0 for r in rows)
    out["oracle_regret"]=sum(r["oracle"]-r["complete"] for r in rows if r["oracle"] is not None)
    for key in ("updates","violation"):
        out[key]=sum(r[key] for r in rows)
    out["actions"]=dict(Counter(r["action"] for r in rows))
    out["feedback"]=dict(Counter(r["feedback_status"] for r in rows))
    out["right_censored"]=sum(r["feedback_due"] is not None and r["feedback_due"]>len(rows) for r in rows)
    return out


def group_cases(fold_rows, fold, scenario, seed):
    return workload([(item,bool(r["stratum"])) for item,r in fold_rows[fold].items()],scenario,seed)


class Journal:
    def __init__(self,db,plan):
        self.db=db
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=0), value TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS replays (case_id TEXT PRIMARY KEY, config TEXT, summary TEXT, trace TEXT)")
            db.execute("INSERT OR IGNORE INTO plan VALUES(0,?)",(canonical(plan),))
        if db.execute("SELECT value FROM plan").fetchone() != (canonical(plan),):
            raise ValueError("Replay checkpoint provenance mismatch")

    def case(self,config,fn):
        ident=digest(config)
        match=self.db.execute("SELECT summary FROM replays WHERE case_id=?",(ident,)).fetchone()
        if match:
            return json.loads(match[0])
        trace=fn()
        summary=metrics(trace)
        with self.db:
            self.db.execute("INSERT INTO replays VALUES(?,?,?,?)",
                            (ident,canonical(config),canonical(summary),canonical(trace)))
        return summary


def grid_run(journal,rows,fit,folds,scenarios,seeds,configurations):
    cached={}
    fold_rows={fold:{i:r for i,r in rows.items() if r["fold"]==fold} for fold in folds}
    result={}
    for name,method,profile,spec in configurations:
        trained=train_initial(fit,profile,spec,Settings(method).direct)
        result[name]=[]
        for fold in folds:
            for scenario in scenarios:
                for seed in seeds:
                    order=group_cases(fold_rows,fold,scenario,seed)
                    k=(order,profile)
                    if k not in cached:
                        cached[k]=oracle([rows[i] for i in order],profile)
                    upper, best=cached[k]
                    config=dict(name=name,method=method,profile=asdict(profile),spec=asdict(spec),
                                fold=fold,scenario=scenario,seed=seed,oracle_total=upper,
                                oracle_applicable=not Settings(method).direct,
                                initialization_sha256=digest(asdict(trained)))
                    summary=journal.case(config,lambda:replay(rows,order,method,profile,spec,trained,
                                                             scenario,seed,best))
                    result[name].append((config,summary))
        print(f"{name}: {len(result[name])} replay cells",flush=True)
    return result


def score(entries):
    return mean_valid(x["complete"] for _,x in entries)


def trend(entries):
    return {s:score([(c,x) for c,x in entries if c["scenario"]==s]) for s in SCENARIOS}


def footprint(entries):
    return (mean(x["starts"] for _,x in entries),mean(x["tokens"] for _,x in entries))


def write_once(path,obj):
    if path.exists():
        if json.loads(path.read_text())!=json.loads(canonical(obj)):
            raise ValueError(f"Existing decision differs: {path}")
    else:
        with path.open("x",encoding="utf-8") as stream:
            json.dump(obj,stream,indent=2,sort_keys=True,allow_nan=False)
            stream.write("\n")


def training(root):
    plan,rows=load(root,"train")
    fit=[r for r in rows.values() if r["fold"]=="fit"]
    folds=("fold-a","fold-b")
    journal_plan=dict(input=file_digest(root/"train.sqlite3"),design=file_digest(DESIGN),
                      code=file_digest(Path(__file__)), stage="training")
    with closing(sqlite3.connect(root/"train-replay.sqlite3")) as db:
        journal=Journal(db,journal_plan)
        profiles=grid_run(journal,rows,fit,folds,SCENARIOS,SEEDS,
                          [(f"budget-{n}","frozen",p,BASE) for n,p in PROFILES.items()])
        top=max(score(v) for v in profiles.values())
        acceptable=[(n,p) for n,p in PROFILES.items() if top-score(profiles[f"budget-{n}"])<=.01]
        pname, profile=min(acceptable,key=lambda np:(np[1].quota,np[1].cap))
        variants={**{n:(profile,s) for n,s in GRID.items()},"depth-10":(replace(profile,depth=10),BASE)}
        tuned=grid_run(journal,rows,fit,folds,SCENARIOS,SEEDS,
                       [(f"tune-{n}","proposed",p,s) for n,(p,s) in variants.items()])
        frozen_trend=trend(profiles[f"budget-{pname}"])
        def rank(n):
            entries=tuned[f"tune-{n}"]
            losses=min(trend(entries)[s]-frozen_trend[s] for s in SCENARIOS)
            return (-score(entries),-losses,*footprint(entries),n)
        name=min(variants,key=rank)
        profile, selected_spec=variants[name]
        comparisons=grid_run(journal,rows,fit,folds,SCENARIOS,SEEDS,
                             [(f"compare-{n}",n,profile,selected_spec) for n in METHODS])
        simple=("frozen","linucb","discounted-linucb")
        simpler=min(simple,key=lambda n:(-score(comparisons[f"compare-{n}"]),
                                         *footprint(comparisons[f"compare-{n}"]),n))
        proposed=comparisons["compare-proposed"]
        reference=comparisons[f"compare-{simpler}"]
        improvement=score(proposed)-score(reference)
        worst=min(trend(proposed)[s]-trend(reference)[s] for s in SCENARIOS)
        recommended="proposed" if improvement>.01 and worst>=-.02 else simpler
        cost_reference=replace(selected_spec,cost=.05)
        ablations=[
            ("ablate-no-updates","proposed",profile,replace(selected_spec,updates=False)),
            ("ablate-no-forgetting","proposed",profile,replace(selected_spec,gamma=1.)),
            ("ablate-no-exploration","proposed",profile,replace(selected_spec,alpha=0.,epsilon=0.)),
            ("ablate-no-probe-state","proposed",profile,replace(selected_spec,use_probe=False)),
            ("ablate-cost-on","proposed",profile,cost_reference),
            ("ablate-cost-off","proposed",profile,replace(cost_reference,cost=0.)),
            ("ablate-immediate","proposed",profile,replace(selected_spec,feedback="immediate")),
            ("ablate-delayed","proposed",profile,selected_spec),
            ("feedback-delay-only","proposed",profile,replace(selected_spec,feedback="delay-only")),
            ("feedback-missing-only","proposed",profile,replace(selected_spec,feedback="missing-only")),
            ("feedback-noise-only","proposed",profile,replace(selected_spec,feedback="noise-only")),
            ("feedback-clean","proposed",profile,replace(selected_spec,feedback="clean")),
        ]
        grid_run(journal,rows,fit,folds,SCENARIOS,SEEDS,ablations)
    freeze=dict(training_input_sha256=journal_plan["input"],
                training_replay_sha256=file_digest(root/"train-replay.sqlite3"),cut=plan["cut"],
                design_lock_sha256=journal_plan["design"], seeds=SEEDS, scenarios=SCENARIOS,
                baseline_methods=METHODS, selected_resource=asdict(profile), resource_label=pname,
                selected_setting=name, proposed_options=asdict(selected_spec), recommendation=recommended,
                best_simpler=simpler, improvement_against_simple=improvement,worst_scenario_difference=worst,
                training_scores={n:score(v) for n,v in (profiles|tuned|comparisons).items()},
                analysis=dict(primary="eligible complete evidence coverage", paired_by="document",
                              bootstrap="2000 paired document draws conditional on realized trajectories",
                              unit="single selected question per paper", no_dev_selection=True),
                settings_grid={f"tune-{n}":dict(profile=asdict(p),spec=asdict(s)) for n,(p,s) in variants.items()})
    write_once(root/"training-freeze.json",freeze)
    print("Frozen training recommendation:",recommended,profile,flush=True)


def development(root):
    plan,rows=load(root,"dev")
    freeze=json.loads((root/"training-freeze.json").read_text())
    if plan["selection_proof"]!=file_digest(root/"training-freeze.json"):
        raise ValueError("Development observations were not collected under this freeze")
    train_plan,train_rows=load(root,"train")
    if freeze["training_input_sha256"]!=file_digest(root/"train.sqlite3"):
        raise ValueError("Training observations changed")
    if {r["doc"] for r in rows.values()} & {r["doc"] for r in train_rows.values()}:
        raise ValueError("Development and training papers overlap")
    fit=[r for r in train_rows.values() if r["fold"]=="fit"]
    profile=Profile(**freeze["selected_resource"])
    chosen=Spec(**freeze["proposed_options"])
    journal_plan=dict(input=file_digest(root/"dev.sqlite3"),freeze=plan["selection_proof"],
                      code=file_digest(Path(__file__)),stage="development")
    with closing(sqlite3.connect(root/"dev-replay.sqlite3")) as db:
        grid_run(Journal(db,journal_plan),rows,fit,("development",),SCENARIOS,SEEDS,
                 [(f"compare-{n}",n,profile,chosen) for n in METHODS])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("training","development"))
    parser.add_argument("--root",type=Path,default=DATA)
    args=parser.parse_args()
    began=perf_counter()
    {"training":training,"development":development}[args.stage](args.root)
    receipt=dict(stage=args.stage,seconds=perf_counter()-began,peak_working_set_bytes=process_memory().peak)
    target=args.root/f"{args.stage}-replay-runtime.json"
    if not target.exists():
        write_once(target,receipt)
    print(receipt,flush=True)
