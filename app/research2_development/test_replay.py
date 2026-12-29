from dataclasses import replace
from itertools import product
import sqlite3
import unittest

from app.research2_controller.budget import BlockBudget
from app.research2_controller.policy import QUERY_FEATURES

from .collect import PLANS, evidence_metrics
from .replay import (BASE, Journal, Profile, admission, oracle, replay, reward, train_initial)


def fixture(n=8):
    rows={}
    for i in range(n):
        entries={}
        for a,plan in PLANS.items():
            grade=int((i%3,a) in {(0,"E"),(1,"H"),(2,"S")} or a=="B" and i%3==2)
            metrics=dict(complete=grade,partial=grade,recall5=grade,mrr5=grade,ndcg5=grade,
                         novel=grade,novel_direct=grade,tokens=110)
            entries[a]=dict(starts=len(plan),rows=10,call_indices=plan,
                            packed={str(k):metrics.copy() for k in (384,512,640)})
        rows[str(i)]=dict(id=str(i),doc=f"p{i}",stratum=i%2,probe_scores=(6,4,2,1,0),
                          probe_distinct=5,query_features=(1.,)+(0.,)*(len(QUERY_FEATURES)-1),
                          actions=entries,calls=[dict(backend=b) for b in
                                                   ("bm25","bm25","bm25","dense","dense")])
    return rows


class ReplayTests(unittest.TestCase):
    def test_oracle_equals_exhaustive_under_shared_quota(self):
        rows=list(fixture(5).values())
        profile=Profile(512,60)
        optimum,_=oracle(rows,profile)
        exhaustive=max(sum(r["actions"][a]["packed"]["512"]["complete"] for r,a in zip(rows,c))
                       for c in product("SECH",repeat=len(rows))
                       if sum(r["actions"][a]["starts"]-1 for r,a in zip(rows,c))<=3)
        self.assertEqual(optimum,exhaustive)

    def test_no_counterfactual_access_before_selected(self):
        rows=fixture()
        profile=Profile()
        prior=train_initial(list(rows.values()),profile,BASE,False)
        _,upper=oracle(list(rows.values()),profile)
        baseline=replay(rows,tuple(rows),"proposed",profile,BASE,prior,"abrupt",11,upper)
        action=baseline[0]["action"]
        for alternate in "SECH":
            if alternate!=action:
                rows["0"]["actions"][alternate]["packed"]["512"]["complete"]=1
        again=replay(rows,tuple(rows),"proposed",profile,BASE,prior,"abrupt",11,upper)
        self.assertEqual([(r["action"],r["reward"]) for r in baseline],
                         [(r["action"],r["reward"]) for r in again])

    def test_read_only_action_menu_uses_reserved_calls(self):
        block=BlockBudget.begin(4,100,0)
        block.open()
        self.assertEqual(admission(block,Profile(),False),("S",))
        self.assertEqual(admission(block,Profile(),True),("D","B"))

    def test_tagged_journal_is_resumable(self):
        with sqlite3.connect(":memory:") as db:
            j=Journal(db,{"version":1})
            self.assertEqual(j.case({"case":1},lambda:[] )["eligible"],0)
            self.assertEqual(j.case({"case":1},lambda:self.fail("repeat requested"))["eligible"],0)
            with self.assertRaises(ValueError):
                Journal(db,{"version":2})

    def test_group_alternatives_and_cost_reward(self):
        a=evidence_metrics(["c","a"],["c"],(frozenset("ab"),frozenset("c")))
        self.assertEqual((a["complete"],a["recall5"]),(1,1))
        a.update(novel=1.,novel_direct=1.)
        self.assertLess(reward({"starts":2},a,replace(BASE,cost=.05)),a["complete"])


if __name__=="__main__":
    unittest.main()
