"""Run a real quadrature experiment with a model and one problem's research notes."""

import argparse
import json
from math import fsum
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from egab import Agent, AgentConfig, OpenAICompatibleModel, ProblemPrior, Tool, select_problem_sources


QUESTION = (
    "A colleague predicts that halving this integrator's grid spacing reduces its absolute error "
    "by a factor of four. Test that prediction at 12 intervals (allow an absolute margin of 0.2 "
    "on the ratio); if the data disagree, register a revised prediction before a second experiment "
    "at 48 intervals. Use the material on grid refinement. For each experiment make the "
    "prediction prospective using /error_ratio. Report the observed ratios, the inference "
    "they support, and its limits."
)


def measure(arguments):
    n = arguments["intervals"]
    def error(count):
        estimate = fsum((i / count) ** 2 for i in range(count)) / count
        return abs(estimate - 1 / 3)
    coarse, fine = error(n), error(2 * n)
    return {"intervals": n, "coarse_error": coarse, "fine_error": fine, "error_ratio": coarse / fine}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Fresh output directory")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    sources = select_problem_sources(QUESTION, [Path(__file__).with_name("refinement-notes.md")])
    args.out.mkdir(parents=True, exist_ok=False)
    prior = ProblemPrior("quadrature-grid-refinement", QUESTION, path=args.out / "problem-prior.json",
                         sources=sources)
    tool = Tool("measure_convergence", "Measure the integration error for x squared on [0,1] on "
                "two grids; returns a numeric error_ratio = coarse_error / fine_error.", {
                    "type": "object", "properties": {"intervals": {"type": "integer", "minimum": 2, "maximum": 4096}},
                    "required": ["intervals"], "additionalProperties": False}, measure)
    model = OpenAICompatibleModel(args.base_url, args.model, temperature=0, max_tokens=2048, timeout=120)
    agent = Agent(model, tools=[tool], config=AgentConfig(max_steps=9, max_model_calls=9, timeout=300))
    result = agent.run(QUESTION, problem_prior=prior)
    (args.out / "trace.json").write_text(json.dumps(result.to_dict(), indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result.status, "answer": result.answer, "tool_calls": result.tool_calls,
                      "model_calls": result.model_calls, "error": result.error}))
    return int(result.status != "completed")


if __name__ == "__main__":
    raise SystemExit(main())
