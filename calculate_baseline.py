import json

with open(
    "data/evaluation/results.json",
    "r",
    encoding="utf-8"
) as file:
    data = json.load(file)


print("Retriever    Recall@1    Recall@5    MRR")
print("-" * 45)


for retriever in [
    "dense",
    "bm25",
    "hybrid"
]:

    recall_1 = sum(
        item[retriever]["recall@1"]
        for item in data
    ) / len(data)

    recall_5 = sum(
        item[retriever]["recall@5"]
        for item in data
    ) / len(data)

    mrr = sum(
        item[retriever]["mrr"]
        for item in data
    ) / len(data)

    print(
        f"{retriever:<10}"
        f"{recall_1:>10.3f}"
        f"{recall_5:>12.3f}"
        f"{mrr:>10.3f}"
    )