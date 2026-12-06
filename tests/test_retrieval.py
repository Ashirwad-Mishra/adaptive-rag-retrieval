import unittest

from app.retrieval.hybrid_retriever import HybridRetriever
from support import DenseSearch, LexicalSearch, document, result


class RetrievalRegressionTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.c, self.d = (
            document("a"), document("b"), document("c"), document("d")
        )

    def hybrid(self, dense, lexical):
        retriever = HybridRetriever([self.a, self.b, self.c, self.d], DenseSearch(dense))
        retriever.bm25_retriever = LexicalSearch(lexical)
        return retriever

    def test_rrf_uses_one_based_ranks_and_constant_60(self):
        retriever = self.hybrid({"q": [(self.a, 0.1), (self.b, 0.2)]}, {"q": []})
        self.assertEqual(retriever.rrf_k, 60)
        self.assertEqual(retriever.dense_k, 10)
        self.assertEqual(retriever.bm25_k, 10)
        fused = retriever.retrieve("q")
        self.assertEqual([row["score"] for row in fused], [1 / 61, 1 / 62])

    def test_rrf_fuses_matching_chunk_ids_between_lists(self):
        retriever = self.hybrid(
            {"q": [(self.a, 0.1), (self.b, 0.2)]},
            {"q": [result(document("b"), 8), result(self.c, 5)]},
        )
        fused = retriever.retrieve("q")
        self.assertEqual([row["document"].metadata["chunk_id"] for row in fused],
                         ["b", "a", "c"])
        self.assertAlmostEqual(fused[0]["score"], (1 / 62) + (1 / 61))

    def test_rrf_ties_preserve_dense_first_and_input_rank(self):
        retriever = self.hybrid(
            {"q": [(self.b, 0.8), (self.a, 0.2)]},
            {"q": [result(self.d, 0.5), result(self.c, 9)]},
        )
        self.assertEqual(
            [row["document"] for row in retriever.retrieve("q")],
            [self.b, self.d, self.a, self.c],
        )

    def test_rrf_truncates_after_fusion(self):
        retriever = self.hybrid(
            {"q": [(self.a, 0.1), (self.b, 0.2)]}, {"q": [result(self.b, 1)]}
        )
        self.assertEqual([x["document"] for x in retriever.retrieve("q", k=1)], [self.b])
