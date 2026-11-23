#!/usr/bin/env python3
"""Retrieve relevant cross-database SQL examples from BIRD Train."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re

SOURCE = "https://github.com/user-attachments/files/15820826/train.json"
STOP = frozenset("a an the is are was were of and that for in to with from on please list show give me".split())
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
WORD = re.compile(r"\w+", re.UNICODE)


def features(question):
    words = [word for word in WORD.findall(NUMBER.sub(" number ", question.casefold())) if word not in STOP]
    return words + list(zip(words, words[1:]))


class Retriever:
    def __init__(self, training):
        self.rows = training
        postings = defaultdict(list)
        document_features = [features(row["question"]) for row in training]
        mean_length = sum(map(len, document_features)) / len(training)
        for idx, document in enumerate(document_features):
            normalization = 1.2 * (0.25 + 0.75 * len(document) / mean_length)
            for feature, frequency in Counter(document).items():
                postings[feature].append((idx, 2.2 * frequency / (frequency + normalization)))
        self.postings = {}
        for feature, matches in postings.items():
            idf = math.log1p((len(training) - len(matches) + 0.5) / (len(matches) + 0.5))
            self.postings[feature] = [(idx, factor * idf) for idx, factor in matches]

    def retrieve(self, question, db_id):
        scores = defaultdict(float)
        for feature in dict.fromkeys(features(question)):
            for idx, score in self.postings.get(feature, ()):
                scores[idx] += score
        query_key = " ".join(question.casefold().split())
        chosen = []
        used = {db_id}
        for idx in sorted(scores, key=lambda idx: (-scores[idx], idx)):
            row = self.rows[idx]
            key = " ".join(row["question"].casefold().split())
            if row["db_id"] in used or key == query_key:
                continue
            chosen.append(idx)
            used.add(row["db_id"])
            if len(chosen) == 3:
                break
        examples = []
        for idx in chosen:
            row = self.rows[idx]
            lines = [f"Example question: {row['question']}"]
            if row["evidence"].strip():
                lines.append(f"Example evidence: {row['evidence']}")
            lines.append("Example SQL: " + row["SQL"].strip())
            examples.append("\n".join(lines))
        return {"train_indices": chosen, "text": "\n\n".join(examples)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--question")
    source.add_argument("--tasks", type=Path)
    parser.add_argument("--db-id", default="")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    raw = args.train.read_bytes()
    training = json.loads(raw)
    retriever = Retriever(training)
    if args.question is not None:
        print(retriever.retrieve(args.question, args.db_id)["text"])
        return
    if args.out is None:
        parser.error("--tasks requires --out")
    tasks = json.loads(args.tasks.read_text())
    train_dbs = {row["db_id"] for row in training}
    if len(training) != 9428 or len(train_dbs) != 69 or train_dbs & {task["db_id"] for task in tasks}:
        raise ValueError("Expected the complete BIRD Train corpus disjoint from Dev databases")
    result = {"train_sha256": sha256(raw).hexdigest(), "train_count": len(training), "source": SOURCE,
              "prompts": {str(task["question_id"]): retriever.retrieve(task["question"], task["db_id"])
                          for task in tasks}}
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Prepared {len(tasks)} prompts from {len(training)} training examples.")


if __name__ == "__main__":
    main()
