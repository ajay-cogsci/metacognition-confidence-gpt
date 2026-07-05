"""metacog — a single uniform Python pipeline for the ChatGPT-metacognition study.

Stages (see metacog.cli):
    generate  -> call each model's API, one xlsx per agent (answer + confidence)
    grade     -> LLM-as-judge fills the Correctness column
    tidy      -> raw xlsx (+ existing Human/GPT) -> combined long DataFrame
    analyze   -> the seven analyses + figures, ported 1:1 from the R scripts
    all       -> generate -> grade -> tidy -> analyze

Everything is driven by models.yaml.
"""

__all__ = ["config", "llm", "generate", "grade", "tidy", "stats", "plotting", "analyses"]
