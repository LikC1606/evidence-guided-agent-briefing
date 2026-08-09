# Third-Party Notice

This task is a hardened, verifier-separated adaptation of the `cifar10` task
distributed with MLAgentBench:

- Project: `https://github.com/snap-stanford/MLAgentBench`
- Upstream task: `MLAgentBench/benchmarks/cifar10`
- Audited source files and SHA-256 values are frozen in the bundled verifier
  config.
- Upstream license: MIT

The original agent-visible training script loaded CIFAR-10 test labels and
reported test accuracy during training. This adaptation instead materializes
public training and calibration splits, an unlabeled final-evaluation image
split, and a verifier-only label bundle. It never downloads data. It is not an
official MLAgentBench or CIFAR-10 leaderboard task or score.

The CIFAR-10 data are not distributed in this wheel. The materializer accepts
only a separately supplied local copy whose standard upstream files match the
published MD5 values recorded in the verifier config. Users remain responsible
for the terms governing their local dataset copy.

The upstream MLAgentBench distribution included the following MIT license text:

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
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.
