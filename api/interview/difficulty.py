"""Deterministic Easy/Medium/Hard state machine.

Rules (from the tech doc, kept deterministic so the demo is predictable):
  correct AND confident   -> +1 level (max Hard), harder/deeper follow-up
  correct but hesitant    -> same level (treated like partial)
  partial                 -> same level, rephrased/guided question
  incorrect               -> -1 level (min Easy), hint plus simpler follow-up
  3 correct in a row at Hard -> Medium on a NEW topic (topic switch)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

LEVELS = ["Easy", "Medium", "Hard"]
HARD_STREAK_LIMIT = 3

# Confidence signal thresholds (client telemetry). Missing telemetry never counts against the candidate.
MIN_EYE_CONTACT_PCT = 50.0
MAX_FILLERS_PER_100_WORDS = 6.0


def is_confident(eye_contact_pct: Optional[float], fillers_per_100_words: Optional[float]) -> bool:
    if eye_contact_pct is not None and eye_contact_pct < MIN_EYE_CONTACT_PCT:
        return False
    if fillers_per_100_words is not None and fillers_per_100_words > MAX_FILLERS_PER_100_WORDS:
        return False
    return True


@dataclass
class Transition:
    previous: str
    new: str
    behaviour: str  # harder_followup | rephrase_guide | hint_simpler | topic_switch
    topic_switch: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {"previous": self.previous, "new": self.new, "behaviour": self.behaviour, "topic_switch": self.topic_switch}


@dataclass
class DifficultyEngine:
    level: str = "Medium"
    hard_correct_streak: int = 0
    history: list = field(default_factory=list)

    def step(self, correct: str, confident: bool) -> Transition:
        """`correct` is 'true' | 'partial' | 'false'. Returns the transition and updates state."""
        previous = self.level
        idx = LEVELS.index(self.level)

        if previous == "Hard" and correct == "true":
            self.hard_correct_streak += 1
        else:
            self.hard_correct_streak = 0

        if self.hard_correct_streak >= HARD_STREAK_LIMIT:
            self.level, self.hard_correct_streak = "Medium", 0
            t = Transition(previous, "Medium", "topic_switch", topic_switch=True)
        elif correct == "true" and confident:
            self.level = LEVELS[min(idx + 1, 2)]
            t = Transition(previous, self.level, "harder_followup")
        elif correct == "false":
            self.level = LEVELS[max(idx - 1, 0)]
            t = Transition(previous, self.level, "hint_simpler")
        else:  # partial, or correct but hesitant
            t = Transition(previous, previous, "rephrase_guide")

        self.history.append(t.new)
        return t

    def to_state(self) -> Dict[str, Any]:
        return {"level": self.level, "hard_correct_streak": self.hard_correct_streak, "history": self.history}

    @classmethod
    def from_state(cls, state: Dict[str, Any]) -> "DifficultyEngine":
        return cls(
            level=state.get("level", "Medium"),
            hard_correct_streak=state.get("hard_correct_streak", 0),
            history=list(state.get("history", [])),
        )
