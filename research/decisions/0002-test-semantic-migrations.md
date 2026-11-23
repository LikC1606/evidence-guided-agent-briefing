---
id: "0002"
title: Test ECC under semantic migrations
status: accepted
date: "2026-11-18"
decided_by: researcher
related:
  - paper/ecc-semantic-migration-protocol.md
  - paper/results/ecc-matched-stage-20261118.md
---

# 0002: Test ECC under semantic migrations

The researcher chose to prioritize migrations that change the meaning of
working SQL (such as a change of units or partition contents) over measuring
average gains on ordinary SQL tasks. The earlier Spider study changed
identifiers and gave both policies the new schema; it remains a separate
stress test. For the next comparison, keep the execution guard and evidence
access common and measure the effect of adding coverage checks.
