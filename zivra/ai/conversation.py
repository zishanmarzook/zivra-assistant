"""Build a conservative request budget without depending on a model tokenizer."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str


def messages(prompt: str, turns: list[Turn], question: str, budget: int = 3072):
    def cost(text):
        return len(text.encode("utf-8")) + 16

    remaining = budget - cost(prompt) - cost(question)
    if remaining < 0:
        raise ValueError("Message exceeds the context budget. Shorten it and retry.")
    recent = []
    for turn in reversed(turns):
        remaining -= cost(turn.question) + cost(turn.answer)
        if remaining < 0:
            break
        recent.append(turn)
    result = [{"role": "system", "content": prompt}]
    for turn in reversed(recent):
        result.extend([{"role": "user", "content": turn.question},
                       {"role": "assistant", "content": turn.answer}])
    return result + [{"role": "user", "content": question}]
