"""Run the authoritative evaluator and export versioned feature rows."""

from app.evaluation.evaluate_retrievers import main


if __name__ == "__main__":
    report = main()
    print(
        f"Exported {report['train_question_count']} train and "
        f"{report['test_question_count']} test feature rows."
    )
