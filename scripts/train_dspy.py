"""Offline DSPy training script for FlawdBot.

Run this outside of production containers to compile and persist
optimized DSPy modules (e.g., the ExtractThought program).
"""
from __future__ import annotations

import logging
from pathlib import Path

import dspy

from ai.dspy_modules import ExtractThought, extract_program, compile_extractor
from config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_training_data() -> list[dspy.Example]:
    """Load or construct training examples for the extractor.

    This is a placeholder; plug in your real dataset here.
    """
    examples: list[dspy.Example] = []
    # TODO: load from JSONL / DB of labeled Discord threads
    # examples.append(
    #     dspy.Example(
    #         thread_title="...",
    #         recent_messages="...",
    #         latest_message="...",
    #         core_problem="...",
    #         sub_issues=[...],
    #         suggested_fixes=[...],
    #     ).with_inputs("thread_title", "recent_messages", "latest_message")
    # )
    return examples


def main() -> None:
    logger.info("Starting DSPy training for ExtractThought")

    trainset = load_training_data()
    if not trainset:
        logger.warning("No training data loaded; skipping compilation.")
        return

    # Compile and cache the program in-process
    compiled = compile_extractor(trainset)
    logger.info("Compiled extractor: %s", compiled)


if __name__ == "__main__":
    main()
