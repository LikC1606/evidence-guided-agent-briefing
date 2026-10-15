#!/usr/bin/env python3
"""Method #2 of the published-baseline sweep: APO / ProTeGi on its own dataset (LIAR).

ProTeGi (Pryzant et al., "Automatic Prompt Optimization with 'Gradient Descent' and Beam Search",
EMNLP 2023, DOI 10.18653/v1/2023.emnlp-main.494) is a *prompt optimiser*, not a retry loop: it
never re-runs a hard example, it rewrites the instruction. The published implementation
(`microsoft/LMOps/prompt_optimization`) is re-implemented here against the WestlakeHPC endpoint:

  predictor    : the initial prompt from the paper's repo (`prompts/liar.md`), answer Yes/No
  minibatch    : random sample of the training split, evaluated with the current prompt
  gradient     : the errors in the minibatch are shown to the model, which lists reasons the
                 prompt got them wrong ("natural-language gradient")
  apply        : the prompt and the gradient are shown to the model, which writes improved prompts
  beam search  : the candidates are scored on training examples and the best `beam_size` survive

Arms:

  zeroshot        : the paper's initial prompt, no optimisation (ProTeGi's own baseline)
  protegi         : the paper's loop
  protegi_egab    : the identical loop, with the EGAB channel spliced into the gradient step

The EGAB channel for this task is the model's own decision evidence: for every error in the
minibatch the optimiser is told not only the true and predicted label but *why the model said
what it said* - a one-sentence statement of which words drove the prediction, elicited from the
predictor itself. That is evidence about the failing cases that the label/prediction pair alone
does not contain, and it is the analogue of "the failing inputs and your own returned values" in
the code setting. The gold labels are of course visible to this optimiser; that is how ProTeGi
works, and it is the same in both optimiser arms.

Budget: the paper's defaults (rounds=6, beam=4, minibatch=64, 4 gradients, 8 MC samples, UCB
evaluation with a 2048-sample budget per round) cost roughly 12k model calls per run. This driver
keeps the algorithm and the shape of every hyper-parameter but reduces the numbers (documented in
plan/egab-reflexion-20261013/apo_liar/RESULTS.md), and spends the identical budget on both
optimiser arms, so the ProTeGi-vs-ProTeGi+EGAB contrast is unaffected.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "plan/egab-reflexion-20261013/data"

# The optimised artifact is the task instruction, which is what ProTeGi's `# Task` section holds in
# the paper's `prompts/liar.md`; the rest of that file frame is fixed scaffolding in our prompt.
INITIAL_PROMPT = ("Determine whether the Statement is a lie (Yes) or not (No) based on the "
                  "Context and other information.")

SYSTEM = "You are a zero-shot classifier. Reply with exactly one word: Yes or No."

REASON_SYSTEM = (
    "You are explaining your own earlier answer, not re-answering. In one short sentence, say "
    "which words of the statement drove the answer. Do not restate the label."
)


def _chat(messages, **kwargs):
    """Plain completion channel - no `enable_thinking` flag.

    On this endpoint `chat_template_kwargs.enable_thinking=False` does not suppress deliberation,
    it makes the model emit its deliberation as ordinary `content` (the separate reasoning channel
    goes empty). For a one-word classifier that destroys the answer, so this driver uses the
    default template and reads the label from `content`.
    """
    from egab_llm_client import chat
    return chat(messages, **kwargs)


# --------------------------------------------------------------------------------------
# data and scoring
# --------------------------------------------------------------------------------------

GLYPH = {1: "Yes", 0: "No"}


def load_split(path: Path, limit: int = 0, seed: int = 20261013) -> list[dict]:
    rows = [json.loads(line) for line in path.open() if line.strip()]
    if limit and limit < len(rows):
        rows = sorted(random.Random(seed).sample(rows, limit), key=lambda r: r["text"])
    return rows


def parse_label(text: str) -> int:
    """The model's label: an explicit `Answer: X`, else the last standalone Yes/No, else -1."""
    explicit = re.findall(r"answer\s*[:\-]\s*(yes|no)\b", text or "", re.I)
    found = explicit or re.findall(r"\b(yes|no)\b", text or "", re.I)
    return -1 if not found else (1 if found[-1].lower() == "yes" else 0)


def render(prompt: str, text: str) -> str:
    return f"{prompt}\n\nText: {text}\n\nAnswer:"


def predict(prompt: str, text: str, model: str, temperature: float, max_tokens: int = 3072,
            timeout: int = 240, retries: int = 5) -> int:
    reply = _chat([{"role": "system", "content": SYSTEM},
                   {"role": "user", "content": render(prompt, text)}],
                  model=model, max_tokens=max_tokens, temperature=temperature,
                  timeout=timeout, retries=retries)
    return parse_label(reply["text"])


def evaluate(prompt: str, examples: list[dict], model: str, temperature: float,
             trace: list | None = None) -> float:
    correct = 0
    for example in examples:
        try:
            pred = predict(prompt, example["text"], model, temperature)
        except Exception as exc:  # noqa: BLE001
            raise Transient(f"{type(exc).__name__}: {exc}"[:200]) from exc
        correct += int(pred == example["label"])
        if trace is not None:
            trace.append({"text": example["text"], "label": example["label"], "pred": pred})
    return correct / max(len(examples), 1)


class Transient(Exception):
    """A model call failed after the client's own retries; the run must be repeated, not scored."""


# --------------------------------------------------------------------------------------
# ProTeGi
# --------------------------------------------------------------------------------------

GRADIENT_TEMPLATE = """I'm trying to write a zero-shot classifier prompt.

My current prompt is:
"{prompt}"

But this prompt gets the following examples wrong:
{errors}

give 2 reasons why the prompt could have gotten these examples wrong.
Wrap each reason with <START> and <END>"""

APPLY_TEMPLATE = """I'm trying to write a zero-shot classifier.

My current prompt is:
"{prompt}"

But it gets the following examples wrong:
{errors}

Based on these examples the problem with this prompt is that {feedback}

Based on the above information, I wrote 1 different improved prompt.
Each prompt is wrapped with <START> and <END>.

The 1 new prompts are:"""

SYNONYM_TEMPLATE = ("Generate a variation of the following instruction while keeping the semantic "
                    "meaning.\n\nInput: {section}\n\nOutput:")


def tagged(text: str, start: str = "<START>", end: str = "<END>") -> list[str]:
    return [m.strip() for m in re.findall(re.escape(start) + r"(.*?)" + re.escape(end), text, re.S)]


def error_block(errors: list[dict], model: str, temperature: float, egab: bool) -> str:
    """The natural-language gradient's view of the minibatch errors (ProTeGi's `_sample_error_str`).

    With `egab` the block also carries each error's decision evidence: the predictor states, in
    its own words, which words drove the wrong answer.
    """
    reasons: dict[int, str] = {}
    if egab and errors:
        listing = "\n".join(f"{i+1}. Text: {e['text']}\n   Your answer was: {GLYPH[e['pred']]}"
                            for i, e in enumerate(errors))
        try:
            reply = _chat([{"role": "system", "content": REASON_SYSTEM},
                           {"role": "user", "content": listing}],
                          model=model, max_tokens=1536, temperature=temperature)
            for i, line in enumerate(reply["text"].splitlines()):
                text = line.strip()
                if text:
                    reasons[i] = text
        except Exception:  # noqa: BLE001 - the optimiser still works without the reasons
            reasons = {}
    blocks = []
    for i, e in enumerate(errors):
        block = (f"## Example {i+1}\nText: \"{e['text'].strip()}\"\nLabel: {GLYPH[e['label']]}\n"
                 f"Prediction: {GLYPH[e['pred']]}\n")
        if egab:
            own = next((v for k, v in reasons.items() if k == i), None)
            block += (f"Model's own stated reason for that prediction: {own}\n" if own else
                      "Model's own stated reason for that prediction: (none given)\n")
        blocks.append(block)
    return "\n".join(blocks)


def task_section(prompt: str) -> str:
    """ProTeGi only rewrites the task instruction, not the whole prompt."""
    match = re.search(r"# Task\n(.*?)\n#", prompt, re.S)
    return match.group(1).strip() if match else prompt.strip()


def expand(candidates: list[str], train: list[dict], opt: dict, model: str, temperature: float,
           egab: bool, rng: random.Random) -> list[str]:
    out = list(candidates)
    for prompt in candidates:
        section = task_section(prompt)
        minibatch = rng.sample(train, min(opt["minibatch_size"], len(train)))
        trace: list[dict] = []
        evaluate(prompt, minibatch, model, temperature, trace=trace)
        errors = [t for t in trace if t["pred"] != t["label"]]
        rng.shuffle(errors)
        new_sections = []
        for g in range(opt["n_gradients"]):
            picked = errors[:opt["errors_per_gradient"]]
            if not picked:
                break
            block = error_block(picked, model, temperature, egab)
            reply = _chat([{"role": "system", "content": "You are a prompt engineer."},
                           {"role": "user", "content": GRADIENT_TEMPLATE.format(
                               prompt=section, errors=block)}],
                          model=model, max_tokens=2048, temperature=temperature)
            for feedback in tagged(reply["text"]):
                applied = _chat([{"role": "system", "content": "You are a prompt engineer."},
                                 {"role": "user", "content": APPLY_TEMPLATE.format(
                                     prompt=section, errors=block, feedback=feedback)}],
                                model=model, max_tokens=3072, temperature=temperature)
                new_sections += tagged(applied["text"])
        for _ in range(opt["mc_samples_per_step"]):
            reply = _chat([{"role": "system", "content": "You rewrite instructions."},
                           {"role": "user", "content": SYNONYM_TEMPLATE.format(section=section)}],
                          model=model, max_tokens=2048, temperature=temperature)
            if reply["text"].strip():
                new_sections.append(reply["text"].strip())
        new_sections = [s for s in dict.fromkeys(new_sections) if s and s != section]
        if len(new_sections) > opt["max_expansion_factor"]:
            new_sections = rng.sample(new_sections, opt["max_expansion_factor"])
        out += [prompt.replace(section, s) for s in new_sections]
    return list(dict.fromkeys(out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["zeroshot", "protegi", "protegi_egab"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA))
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--beam-size", type=int, default=2)
    ap.add_argument("--minibatch-size", type=int, default=16)
    ap.add_argument("--n-gradients", type=int, default=2)
    ap.add_argument("--errors-per-gradient", type=int, default=3)
    ap.add_argument("--mc-samples-per-step", type=int, default=1)
    ap.add_argument("--max-expansion-factor", type=int, default=6)
    ap.add_argument("--score-examples", type=int, default=24)
    ap.add_argument("--test-examples", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261013)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    data = Path(args.data_dir)
    train = load_split(data / "liar_train.jsonl")
    test = load_split(data / "liar_test.jsonl", args.test_examples, args.seed)
    scoring = load_split(data / "liar_train.jsonl", args.score_examples, args.seed + 1)
    opt = {"minibatch_size": args.minibatch_size, "n_gradients": args.n_gradients,
           "errors_per_gradient": args.errors_per_gradient,
           "mc_samples_per_step": args.mc_samples_per_step,
           "max_expansion_factor": args.max_expansion_factor}

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    log = outdir / f"apo_liar_{args.arm}.jsonl"

    print(f"[apo_liar/{args.arm}] train={len(train)} scoring={len(scoring)} test={len(test)}",
          flush=True)
    started = time.time()
    if args.arm == "zeroshot":
        while True:
            try:
                accuracy = evaluate(INITIAL_PROMPT, test, args.model, args.temperature)
                break
            except Transient as exc:
                print(f"[apo_liar/{args.arm}] transient: {exc}; retrying in 60s", flush=True)
                time.sleep(60)
        row = {"arm": args.arm, "round": 0, "prompt": INITIAL_PROMPT, "test_accuracy": accuracy,
               "n_test": len(test), "elapsed_s": round(time.time() - started, 1)}
        log.write_text(json.dumps(row) + "\n")
        print(f"[apo_liar/{args.arm}] test accuracy {accuracy:.3f} ({len(test)} examples)",
              flush=True)
        return

    # The optimisation is expensive, so every round is checkpointed: a transient endpoint error
    # stops the run without losing the rounds already paid for, and re-running resumes from the
    # checkpoint instead of starting over.
    state_path = outdir / f"apo_liar_{args.arm}.state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    candidates = state.get("candidates") or [INITIAL_PROMPT]
    history = state.get("history") or []
    first_round = state.get("next_round", 0)
    if first_round:
        print(f"[apo_liar/{args.arm}] resuming at round {first_round}", flush=True)
    for round_index in range(first_round, args.rounds + 1):
        while True:
            try:
                if round_index > 0:
                    candidates = expand(candidates, train, opt, args.model, args.temperature,
                                        args.arm == "protegi_egab", rng)
                scored = [(evaluate(prompt, scoring, args.model, args.temperature), prompt)
                          for prompt in candidates]
                break
            except Transient as exc:
                print(f"[apo_liar/{args.arm}] round {round_index} transient: {exc}; retrying in "
                      f"60s", flush=True)
                time.sleep(60)
        scored.sort(key=lambda pair: -pair[0])
        candidates = [p for _s, p in scored[:args.beam_size]]
        history.append({"round": round_index, "scores": [round(s, 3) for s, _p in scored],
                        "best": candidates[0]})
        state_path.write_text(json.dumps({"candidates": candidates, "history": history,
                                          "next_round": round_index + 1}))
        print(f"[apo_liar/{args.arm}] round {round_index}: {len(scored)} candidates, best train "
              f"score {scored[0][0]:.3f}, {round(time.time() - started, 1)}s", flush=True)

    accuracy = evaluate(candidates[0], test, args.model, args.temperature)
    row = {"arm": args.arm, "round": args.rounds, "prompt": candidates[0],
           "test_accuracy": accuracy, "n_test": len(test), "history": history,
           "elapsed_s": round(time.time() - started, 1)}
    log.write_text(json.dumps(row) + "\n")
    state_path.unlink(missing_ok=True)
    print(f"[apo_liar/{args.arm}] final prompt test accuracy {accuracy:.3f} "
          f"({len(test)} examples)", flush=True)


if __name__ == "__main__":
    main()
