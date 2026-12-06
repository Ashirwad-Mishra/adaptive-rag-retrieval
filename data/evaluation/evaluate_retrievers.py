"""Compatibility entry point for the consolidated retrieval evaluator."""

if __package__ in (None, ""):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.evaluation.evaluate_retrievers import evaluate, main

__all__ = ["evaluate", "main"]


if __name__ == "__main__":
    main()
