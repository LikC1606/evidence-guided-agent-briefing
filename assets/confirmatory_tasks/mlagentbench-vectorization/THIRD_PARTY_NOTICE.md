# Third-Party Notice

This task is a hardened, independently evaluated adaptation of the
`vectorization` task distributed with MLAgentBench:

- Project: `https://github.com/snap-stanford/MLAgentBench`
- Upstream task file: `MLAgentBench/benchmarks/vectorization/env/train.py`
- Audited local source SHA-256: `fe9442577dc78d1e53657f9ddf0904272d70de2b8e8759a531a484c68e2cbcf5`
- Upstream license: MIT

The adaptation removes self-reported timing, adds hidden deterministic
correctness cases, measures repeated execution inside a verifier-controlled
process, and separates agent-visible files from verifier-only files. It is not
an official MLAgentBench leaderboard task or score.

The `prior_v1/source_snapshots/` directory also contains short attributed
excerpts from the NumPy 2.3 API documentation for `sliding_window_view`,
`einsum`, and `matmul`:

- Project: `https://numpy.org/`
- Documentation: `https://numpy.org/doc/2.3/`
- License: BSD-3-Clause (`https://numpy.org/doc/stable/license.html`)

These excerpts are frozen as provenance evidence for falsifiable route cards;
they do not assert task-specific correctness or speedup.

The upstream distribution included the following MIT license text:

> MIT License
>
> Copyright (c) [year] [fullname]
>
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in
> all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.
