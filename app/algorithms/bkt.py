"""Small, explainable Bayesian Knowledge Tracing implementation."""

from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class BKTParameters:
    initial: float = 0.25
    learn: float = 0.12
    guess: float = 0.20
    slip: float = 0.10

    def validate(self) -> None:
        for name, value in vars(self).items():
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")

DEFAULT_PARAMETERS = BKTParameters()

def update_mastery(prior: float, correct: bool, params: BKTParameters = DEFAULT_PARAMETERS):
    """Return post-learning mastery probability and an audit trail."""
    params.validate()
    if not 0.0 <= prior <= 1.0:
        raise ValueError("prior must be between 0 and 1")
    if correct:
        evidence = prior * (1.0 - params.slip) + (1.0 - prior) * params.guess
        posterior = prior * (1.0 - params.slip) / evidence if evidence else prior
    else:
        evidence = prior * params.slip + (1.0 - prior) * (1.0 - params.guess)
        posterior = prior * params.slip / evidence if evidence else prior
    after = posterior + (1.0 - posterior) * params.learn
    after = round(min(1.0, max(0.0, after)), 6)
    return after, {"prior": round(prior, 6), "correct": correct, "posterior_from_evidence": round(posterior, 6), "after_learning": after}

def mastery_status(probability: float, attempts: int) -> str:
    if attempts == 0: return "unassessed"
    if probability < 0.40: return "weak"
    if probability < 0.80: return "learning"
    return "mastered"
