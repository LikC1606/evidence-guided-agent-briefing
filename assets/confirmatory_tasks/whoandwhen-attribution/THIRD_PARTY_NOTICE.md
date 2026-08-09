# Third-Party Notice

This materializer creates a hardened task from the Algorithm-Generated subset
of Who&When distributed by the A2P project:

- Project: `https://github.com/ResearAI/A2P`
- Audited local commit: `7953d780c85054721a7b4bf246bcf60a16bb28af`
- Source subset: `Who&When/Algorithm-Generated`
- Upstream license: MIT

The hardened task whitelists agent-visible fields, pseudonymizes case IDs,
places attribution labels in a verifier-only bundle, uses strict equality
instead of substring scoring, counts missing predictions as wrong, and records
all excluded and reserved source identities. It is not an official Who&When or
A2P leaderboard score.

MIT License

Copyright (c) 2025 A2P Research Team - Westlake University

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
