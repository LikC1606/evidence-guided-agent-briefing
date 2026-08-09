# Third-Party Notice

This package contains code for materializing a derived evaluation task from
the Yelp Review Full dataset hosted at
`https://huggingface.co/datasets/yelp_review_full`.

The dataset itself is not distributed with this repository or wheel. The
materializer accepts only a local copy of the pinned Hugging Face dataset
snapshot, verifies its content hashes, and records that no download was
performed. Dataset use remains subject to the Yelp Dataset Agreement described
by the upstream dataset card.

The generated task is a hardened, deterministic subset for EGAB research. Its
endpoint is not an official Yelp Review Full leaderboard result.
