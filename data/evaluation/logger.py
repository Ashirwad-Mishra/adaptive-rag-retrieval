import json
from pathlib import Path


LOG_FILE = Path("data/evaluation_runs.jsonl")


def log_run(result):

    LOG_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with LOG_FILE.open(
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                result,
                ensure_ascii=False
            )
            + "\n"
        )