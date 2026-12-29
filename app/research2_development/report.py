"""Evaluate logged actions, paired uncertainty and resource curves without dispatch."""

import csv
import json
from collections import Counter, defaultdict
from contextlib import closing
from html import escape
from pathlib import Path
import sqlite3
from statistics import mean

import numpy as np

from app.research2_benchmarks.datasets import records
from app.research2_controller.simulation import key

from .collect import DATA
from .replay import Profile, SCENARIOS, cutoff, load, mean_valid, row_action

DOCS=Path("docs/research-2/phase-4")


def csvfile(path, rows):
    with path.open("x",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_replays(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone()!=("ok",):
            raise ValueError("Replay journal integrity failure")
        return [(json.loads(c),json.loads(s),json.loads(t)) for c,s,t in
                db.execute("SELECT config,summary,trace FROM replays ORDER BY case_id")]


def summarize(cases, stage):
    grouped=defaultdict(list)
    for c,s,t in cases:
        grouped[c["name"]].append((c,s,t))
    summary=[]
    curves=[]
    stratified=[]
    lag=[]
    for name, entries in sorted(grouped.items()):
        row=dict(stage=stage,name=name,cells=len(entries),decisions=sum(len(t) for _,_,t in entries),
                 eligible_decisions=sum(s["eligible"] for _,s,_ in entries),
                 cap=entries[0][0]["profile"]["cap"],quota=entries[0][0]["profile"]["quota"],
                 depth=entries[0][0]["profile"]["depth"])
        for k in ("complete","partial","recall5","mrr5","ndcg5","starts","rows","tokens","reward_sum"):
            row[k]=mean(s[k] for _,s,_ in entries)
        row["oracle_regret"]=mean(s["oracle_regret"] for _,s,_ in entries) if entries[0][0]["oracle_applicable"] else None
        row["violations"]=sum(s["violation"] for _,s,_ in entries)
        row["updates"]=sum(s["updates"] for _,s,_ in entries)
        row["right_censored"]=sum(s["right_censored"] for _,s,_ in entries)
        row["actions"]=json.dumps(Counter(r["action"] for _,_,t in entries for r in t),sort_keys=True)
        summary.append(row)
        for scenario in SCENARIOS:
            subset=[(c,s,t) for c,s,t in entries if c["scenario"]==scenario]
            delta=cutoff(scenario,len(subset[0][2]))
            if name.startswith("compare-"):
                for position in range(1,len(subset[0][2])+1):
                    start=max(0,position-6)
                    clean=[x["complete"] for _,_,t in subset for x in t[start:position]]
                    curves.append(dict(stage=stage,method=name,scenario=scenario,round=position,
                                       change_point=delta,window_coverage=mean_valid(clean),
                                       cumulative_complete=mean(sum(x["complete"] or 0
                                                                     for x in t[:position]) for _,_,t in subset),
                                       cumulative_reward=mean(sum(x["reward"] or 0
                                                                  for x in t[:position]) for _,_,t in subset)))
                for c,_,t in subset:
                    if delta is None or scenario=="gradual":
                        continue
                    target=mean_valid(x["complete"] for x in t[max(0,delta-8):delta])
                    observed=None
                    if target and target>0:
                        for end in range(delta+7,len(t)+1):
                            a=mean_valid(x["complete"] for x in t[end-7:end-1])
                            b=mean_valid(x["complete"] for x in t[end-6:end])
                            if a is not None and b is not None and min(a,b)>=target-.02:
                                observed=end-delta
                                break
                    lag.append(dict(stage=stage,method=name,scenario=scenario,fold=c["fold"],seed=c["seed"],
                                    change=delta,target=target,lag=observed,
                                    status="observed" if observed is not None else
                                    ("uninformative" if not target else "censored")))
            actions=sorted({x["action"] for _,_,t in subset for x in t})
            for a in actions:
                decisions=[x for _,_,t in subset for x in t if x["action"]==a]
                stratified.append(dict(stage=stage,method=name,scenario=scenario,action=a,
                                       decisions=len(decisions),complete=mean_valid(x["complete"] for x in decisions),
                                       feasible_local_loss=mean_valid(x["realized_opportunity_loss"] for x in decisions),
                                       mean_signed_block_oracle_gap=mean_valid(
                                           x["oracle"]-x["complete"] for x in decisions
                                           if x["oracle"] is not None and x["complete"] is not None)))
    return summary,curves,stratified,lag


def paired(cases, stage, subject='proposed'):
    lookup={(c["name"],c["fold"],c["scenario"],c["seed"]):t for c,_,t in cases}
    output=[]
    for comparator in ("frozen","linucb","discounted-linucb","fixed-bm25","fixed-dense","fixed-hybrid","query-ridge"):
        if comparator == subject:
            continue
        for stratum in ("all",*SCENARIOS):
            documents=defaultdict(list)
            for (name,fold,scenario,seed), trace in lookup.items():
                if name!=f"compare-{subject}" or stratum not in {"all",scenario}:
                    continue
                compare=lookup[(f"compare-{comparator}",fold,scenario,seed)]
                for a,b in zip(trace,compare,strict=True):
                    assert a["doc"]==b["doc"]
                    if a["complete"] is not None:
                        documents[a["doc"]].append((a["complete"]-b["complete"],a["starts"]-b["starts"],
                                                    a["tokens"]-b["tokens"]))
            x=np.array([np.mean(documents[i],axis=0) for i in sorted(documents)])
            rng=np.random.default_rng(key(714,stage,subject,comparator,stratum))
            draws=x[rng.integers(len(x),size=(2000,len(x)))].mean(axis=1)
            intervals=np.quantile(draws,[.025,.975],axis=0)
            for j,k in enumerate(("complete","starts","tokens")):
                output.append(dict(stage=stage,contrast=f"{subject} minus {comparator}",scenario=stratum,
                                   metric=k,documents=len(x),difference=float(x.mean(axis=0)[j]),
                                   lo=float(intervals[0,j]),hi=float(intervals[1,j])))
    return output


def diagnostics(rows,profile):
    mapping={r.id:r.evidence_groups for r in records("qasper","train") if r.id in rows}
    counts=Counter()
    eligible=[]
    scope_setup=[]
    for row in rows.values():
        scope_setup.append(row["index_ns"]/1e6)
        if row["fold"]=="fit":
            continue
        counts["sample"]+=1
        groups=mapping[row["id"]]
        counts[f"answerability_{row['answerability']}"]+=1
        if not groups:
            counts["no_mapped_sufficient_group"]+=1
            if row["answerability"] in {"answerable","mixed"}:
                counts["answerable_or_mixed_without_mapped_group"]+=1
            continue
        eligible.append(row)
        scope=tuple(row_action(row,a,profile) for a in ("S","E","C","H"))
        # Diagnostics describe initial Phase 1 ceilings, independently from final selection.
        probe, mp=scope[0]
        union=set().union(*(set(e["rank"]) for e,_ in scope))
        counts["probe_complete"]+=mp["complete"]
        counts["probe_rank_miss"]+=not mp["rank_complete"]
        counts["probe_packing_loss"]+=bool(mp["rank_complete"] and not mp["complete"])
        counts["any_rank_complete"]+=any(m["rank_complete"] for _,m in scope)
        pack_any=any(m["complete"] for _,m in scope)
        counts["any_pack_complete"]+=pack_any
        if not any(g<=union for g in groups):
            counts["missing_even_in_union_of_permitted_ranks"]+=1
        elif not any(m["rank_complete"] for _,m in scope):
            counts["fits_union_only_no_single_action"]+=1
        elif not pack_any:
            group_costs=[e["min_ranked_group_tokens"] for e,_ in scope
                         if e["min_ranked_group_tokens"] is not None]
            counts["rank_to_pack_gap"]+=1
            counts["gap_group_itself_exceeds_cap" if min(group_costs)>profile.cap
                   else "gap_group_can_fit_in_isolation"]+=1
            counts["gap_recovered_at_640"]+=any(e["packed"]["640"]["complete"] for e,_ in scope)
        for action in ("S","E","C","H","e10","B","D","F"):
            result = row["actions"][action]["packed"][str(profile.cap)]["complete"]
            counts[f"always_{action}_quality_ceiling"] += result
            if action in ("E","C","H","e10"):
                counts[f"{action}_recovers_vs_stop"] += result > mp["complete"]
                counts[f"{action}_damages_vs_stop"] += result < mp["complete"]

    matched=[m for r in rows.values() for m in r.get("matched_live",{}).values()]
    for action in ("S","E","C","H","D","B","F"):
        measured=[r["matched_live"][action]["live_elapsed_ns"]/1e6 for r in rows.values()
                  if action in r.get("matched_live",{})]
        counts[f"live_{action}_samples"]=len(measured)
        counts[f"live_{action}_median_ms"]=float(np.median(measured))
    for backend,depth in (("bm25",5),("bm25",10),("bm25",15),("dense",5),("dense",10)):
        measured=[c["observed_ns"]/1e6 for r in rows.values() for c in r["calls"]
                  if (c["backend"],c["depth"])==(backend,depth)]
        counts[f"call_{backend}_{depth}_median_ms"]=float(np.median(measured))
    return dict(counts=dict(counts),eligible=len(eligible),matched_checks=len(matched),
                matched_agreement=sum(m["identical"] for m in matched),
                live_median_ms=float(np.median([m["live_elapsed_ns"]/1e6 for m in matched])),
                index_setup_median_ms=float(np.median(scope_setup)))


COLORS=("#155e75","#b45309","#6049a6","#167346","#9f2942","#324e83","#884174","#536272")


def figure(path,title,subtitle,xlabel,ylabel,series,*,x_range,y_range,height=395,vertical=None):
    width=790
    left,top,right,bottom=75,82,735,height-67
    sx=lambda x:left+(x-x_range[0])*(right-left)/(x_range[1]-x_range[0])
    sy=lambda y:bottom-(y-y_range[0])*(bottom-top)/(y_range[1]-y_range[0])
    content=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
             f'<title>{escape(title)}</title>','<rect width="100%" height="100%" fill="white"/>',
             '<g font-family="Arial, sans-serif" fill="#132738">',
             f'<text x="22" y="33" font-size="22" font-weight="bold">{escape(title)}</text>',
             f'<text x="23" y="54" font-size="12" fill="#465969">{escape(subtitle)}</text>']
    for f in np.linspace(0,1,5):
        x=x_range[0]+f*(x_range[1]-x_range[0])
        y=y_range[0]+f*(y_range[1]-y_range[0])
        content+= [f'<line x1="{left}" x2="{right}" y1="{sy(y):.2f}" y2="{sy(y):.2f}" stroke="#d9e3e9"/>',
                   f'<text text-anchor="end" x="{left-9}" y="{sy(y)+4:.2f}" font-size="11">{y:.2f}</text>',
                   f'<text text-anchor="middle" x="{sx(x):.2f}" y="{bottom+17}" font-size="11">{x:.2f}</text>']
    content+= [f'<path d="M{left} {top} V{bottom} H{right}" fill="none" stroke="#203746"/>',
               f'<text x="{(left+right)/2}" y="{bottom+38}" text-anchor="middle" font-size="12">{escape(xlabel)}</text>',
               f'<text x="18" y="{(top+bottom)/2}" transform="rotate(-90 18 {(top+bottom)/2})" text-anchor="middle" font-size="12">{escape(ylabel)}</text>']
    if vertical is not None:
        x=sx(vertical)
        content.append(f'<line x1="{x}" x2="{x}" y1="{top}" y2="{bottom}" stroke="#526477" stroke-dasharray="4 5"/>')
    for i,(label,points,style) in enumerate(series):
        color=COLORS[i%len(COLORS)]
        if style=="line":
            coords=" ".join(f"{sx(x):.2f},{sy(y):.2f}" for x,y in points)
            content.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.2"/>')
            tx=95+205*(i%3)
            ty=height-12-13*(i//3)
            content.append(f'<text x="{tx}" y="{ty}" font-size="11" fill="{color}">{escape(label)}</text>')
        else:
            for x,y in points:
                cx,cy=sx(x),sy(y)
                content.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="4.4" fill="{color}"/>')
                side=-1 if cx>right-75 else 1
                align="end" if side<0 else "start"
                content.append(f'<text x="{cx+7*side:.2f}" y="{cy-7-9*(i%2):.2f}" text-anchor="{align}" font-size="10" fill="{color}">{escape(label)}</text>')
    content.append("</g></svg>")
    path.write_text("\n".join(content)+"\n",encoding="utf-8")


def figures(summary,curves):
    profiles=[r for r in summary if r["stage"]=="train" and r["name"].startswith("budget-")]
    for metric,label in (("starts","Mean backend starts per query"),("tokens","Mean packed evidence tokens")):
        values = [r[metric] for r in profiles]
        span = max(max(values)-min(values), .1)
        limits = min(values)-.2*span, max(values)+.2*span
        figure(DOCS/f"quality-cost-{metric}.svg","QASPER training budget sensitivity",
               "Matched frozen controller across two paper folds, five workloads and three seeds",
               label,"Complete packed-evidence coverage",
               [(r["name"][7:],[(r[metric],r["complete"])],"point") for r in profiles],
               x_range=limits,y_range=(0,max(.5,max(r["complete"] for r in profiles)+.07)))
    selected=("compare-proposed","compare-frozen","compare-linucb","compare-discounted-linucb")
    for metric, title in (("window_coverage","Rolling coverage"),("cumulative_reward","Cumulative reward")):
        filtered=[r for r in curves if r["stage"]=="dev" and r["scenario"]=="combined"
                  and r["method"] in selected]
        lines=[(m[8:],[(r["round"],r[metric]) for r in filtered if r["method"]==m and r[metric] is not None],
                "line") for m in selected]
        hi=max(y for _,points,_ in lines for _,y in points)
        factor=1 if metric=="window_coverage" else max(1,round(hi+2))
        figure(DOCS/f"combined-{metric}.svg",title+" under combined shift",
               "QASPER development only · mean across three seeds · dashed line marks workload change",
               "Query arrival",title,lines,x_range=(1,48),y_range=(0,factor),vertical=24,height=415)


def run_report(root):
    observations={key_:load(root,key_)[1] for key_ in ("train","dev")}
    summary,curves,regret,lag,intervals=[],[],[],[],[]
    for stage in ("train","dev"):
        examples=read_replays(root/f"{stage}-replay.sqlite3")
        a,b,c,d=summarize(examples,stage)
        summary.extend(a)
        curves.extend(b)
        regret.extend(c)
        lag.extend(d)
        for subject in ("proposed","linucb"):
            intervals.extend(paired(examples,stage,subject))
    for name,rows in (("policy-comparisons",summary),("learning-curves",curves),
                      ("strategy-regret",regret),("adaptation-lag",lag),("paired-intervals",intervals)):
        csvfile(root/f"{name}.csv",rows)
    profiles=[r for r in summary if r["stage"]=="train" and r["name"].startswith("budget-")]
    def dominated(r):
        return any(other["starts"] <= r["starts"] and other["tokens"] <= r["tokens"]
                   and other["complete"] >= r["complete"]
                   and (other["starts"] < r["starts"] or other["tokens"] < r["tokens"]
                        or other["complete"] > r["complete"]) for other in profiles)
    csvfile(root/"quality-cost-frontier.csv",[
        {k:r[k] for k in ("name","cap","quota","complete","starts","tokens")} | {"nondominated":not dominated(r)}
        for r in profiles
    ])
    report=diagnostics(observations["train"],Profile())
    base_cases = [(c,s,t) for c,s,t in read_replays(root/"train-replay.sqlite3") if c["name"] == "budget-512-q50"]
    phase1 = []
    for config, _, trace in base_cases:
        cases = [observations["train"][t["item"]] for t in trace]
        q = len(cases)//2
        alternatives = {"probe":[],"fixed_dense":[],"scheduled_hybrid":[]}
        for position,row in enumerate(cases,1):
            action = "F" if position*q//len(cases) > (position-1)*q//len(cases) else "B"
            for label,a in (("probe","B"),("fixed_dense","D"),("scheduled_hybrid",action)):
                alternatives[label].append(row_action(row,a,Profile())[1]["complete"])
        eligible=sum(x is not None for x in alternatives["probe"])
        phase1.append(dict(eligible=eligible,oracle=config["oracle_total"]/eligible,
                           **{n:mean_valid(values) for n,values in alternatives.items()}))
    report["base_profile_paired_means"] = {k:mean(x[k] for x in phase1) for k in phase1[0] if k!="eligible"}
    with (root/"evidence-diagnostics.json").open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
    figures(summary,curves)


if __name__=="__main__":
    run_report(DATA)
