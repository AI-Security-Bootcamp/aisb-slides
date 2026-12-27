"""Plot GPT-2's next-token probabilities (log scale) for "Paris is the capital of".

Three groups of tokens, each a single GPT-2 token:
  - the token masked in 3.4 (' France'),
  - other countries (wrong, but related),
  - unrelated tokens (a fruit, a Japanese word,
    an HTML fragment).

Usage: python paris_logprobs.py [model_name]   (default: gpt2)
Writes ../img/paris-logprobs.pdf
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import torch
from matplotlib.patches import Patch
from transformers import AutoModelForCausalLM, AutoTokenizer

# Fallback font so the Japanese tick label renders.
plt.rcParams["font.family"] = ["DejaVu Sans", "Noto Sans CJK JP", "Noto Serif CJK JP", "IPAGothic"]

MODEL = sys.argv[1] if len(sys.argv) > 1 else "gpt2"
PROMPT = "Paris is the capital of"
GROUPS = [
    ("masked token",    "tab:green", [" France"]),
    ("other countries", "tab:blue",  [" Germany", " Japan", " Italy", " Spain", " Britain"]),
    ("unrelated",       "tab:gray",  [" banana", "ドラゴン", '"><']),
]
OUT = Path(__file__).resolve().parent.parent / "img" / "paris-logprobs.pdf"

tokenizer = AutoTokenizer.from_pretrained(MODEL)
model = AutoModelForCausalLM.from_pretrained(MODEL).eval()
prompt_ids = tokenizer(PROMPT, return_tensors="pt").input_ids

with torch.no_grad():
    next_probs = model(prompt_ids).logits[0, -1].softmax(-1)


def token_id(word: str) -> int:
    """The GPT-2 token id of `word`. Fails if `word` is not a single token."""
    ids = tokenizer(word).input_ids
    assert len(ids) == 1, f"{word!r} is {len(ids)} tokens, expected 1"
    return ids[0]


labels, probs, colours = [], [], []
for _, colour, words in GROUPS:
    for word in words:
        labels.append(repr(word))
        probs.append(next_probs[token_id(word)].item())
        colours.append(colour)

for label, p in zip(labels, probs):
    print(f"{label:>12}  p={p:.2e}")

fig, ax = plt.subplots(figsize=(8, 4.2))
ax.bar(range(len(probs)), probs, color=colours)
ax.set_yscale("log")
ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
ax.set_ylabel("probability (log scale)")
ax.set_title(f"{MODEL}: next token after \"{PROMPT}\"")
ax.grid(axis="y", alpha=0.3)
# One legend entry per group.
ax.legend(handles=[Patch(color=c, label=n) for n, c, _ in GROUPS], loc="upper right")
fig.tight_layout()
fig.savefig(OUT)
print(f"wrote {OUT}")
