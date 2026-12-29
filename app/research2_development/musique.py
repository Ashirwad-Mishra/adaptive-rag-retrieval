"""Administrative audit for a proposed fixed-candidate MuSiQue secondary protocol."""

from collections import Counter, defaultdict
import json

from app.research2_benchmarks.datasets import records
from app.research2_controller.musique_audit import keys
from app.research2_controller.simulation import key
from app.research2_benchmarks.windows_memory import process_memory

from .collect import DATA

LINK = ("question","gold","gold_group","hop_id","hop_text")


def review():
    dev=[(r.id,keys(r)) for r in records("musique-ans","dev")]
    parent=list(range(len(dev)))

    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i

    seen={}
    for i,(_,k) in enumerate(dev):
        for field in LINK:
            for value in k[field]:
                prior=seen.setdefault((field,value),i)
                parent[find(i)]=find(prior)
    groups=defaultdict(list)
    for i,row in enumerate(dev):
        groups[find(i)].append(row)
    ordered=sorted(groups.values(),key=lambda group:(key(814,"reserve",min(i for i,_ in group)),
                                                      min(i for i,_ in group)))
    reserve=[]
    used=set()
    for group in ordered:
        if len(reserve)+len(group)<=600:
            reserve.extend(group)
            used.update(i for i,_ in group)
    tuning=[(i,k) for i,k in dev if i not in used]
    target={f:set().union(*(k[f] for _,k in reserve)) for f in dev[0][1]}
    calibration={f:set().union(*(k[f] for _,k in tuning)) for f in dev[0][1]}
    assert all(not target[f]&calibration[f] for f in LINK)
    overlap=Counter()
    for r in records("musique-ans","train"):
        overlap["train_total"]+=1
        k=keys(r)
        any_target=bool(k["paragraph"]&target["gold"])
        gold_reuse=bool(k["gold"] & target["paragraph"])
        linked=any(k[f]&target[f] for f in LINK)
        overlap["purged_target_supervised_or_lineage"]+=any_target or linked
        overlap["candidate_title_exposure"]+=bool(k["title"]&target["title"])
        overlap["candidate_paragraph_exposure"]+=bool(k["paragraph"]&target["paragraph"])
        overlap["train_candidate_exposes_reserve_gold"]+=any_target
        overlap["train_gold_in_reserve_candidates"]+=gold_reuse
        overlap["train_target_or_hop_link"]+=linked
    return dict(reserve_rows=len(reserve),dev_complement_rows=len(tuning),
                dev_components=len(groups),
                reserve_components=sum(group[0][0] in used for group in groups.values()),
                reserved_largest_component=max(len(group) for group in groups.values() if group[0][0] in used),
                residual_dev_calibration_paragraph_exposure=len(target["gold"]&calibration["paragraph"]),
                dev_calibration_rows_to_quarantine=sum(bool(k["paragraph"]&target["gold"]) for _,k in tuning),
                train=overlap,eligible_train=overlap["train_total"]-overlap["purged_target_supervised_or_lineage"],
                reserve_identity_hash=__import__("hashlib").sha256("\n".join(sorted(used)).encode()).hexdigest(),
                peak_working_set_bytes=process_memory().peak)


if __name__=="__main__":
    result=review()
    with (DATA/"musique-fixed-candidate-protocol.json").open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2,sort_keys=True)
    print(result,flush=True)
