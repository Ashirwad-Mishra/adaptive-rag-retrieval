from app.evaluation.evaluate_retrievers import evaluate


def build_dataset():
    report = evaluate()
    print(
        "Feature dataset refreshed from held-out experiment "
        f"with {report['train_question_count']} train and "
        f"{report['test_question_count']} test questions."
    )


if __name__ == "__main__":
    build_dataset()
