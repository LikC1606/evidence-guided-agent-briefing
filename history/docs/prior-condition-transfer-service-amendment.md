# Service endpoint amendment

Date: 2026-10-05. Applies before any usable model response in this cohort.

The original first block sent 120 requests to the client's default endpoint
https://hpc-api.westlake.edu.cn/v1. All received HTTP 401, one HTTP attempt per
cell, without a model response. The client's correct configured WestlakeHPC
gateway is http://47.114.62.223/v1. A read-only /models check accepted the
existing WESTLAKEHPC_API_KEY and listed deepseek and glm-flash. Workspace Codex
auth belongs to a different model allocation and is not used for this study.

The original manifest and 120 raw failures remain immutable. Its other 360
cells remain unrun at the incorrect endpoint. The corrected execution is
stored separately, linked to the original manifest and failure-log hashes.
It retains all 480 original cell IDs, complete prompt bytes, schedule, aliases,
temperature, token limit, timeout, scoring and independent task inputs. No
model output was available to guide this amendment or task selection.

The corrected gateway receives at most one HTTP attempt per cell, without
content retries or completion expansion. Together with the 120 original
failed attempts, this schedules at most 600 HTTP attempts, below the original
global ceiling of 960. Each corrected cell has the same gateway budget; the
earlier failures are additional service overhead, not additional generations.
Corrected transport failures still count in the corrected 480-cell denominator.
Old failures are reported separately rather than pooled as model outcomes.
Actual gateway/model IDs and token usage remain in raw API attempt records.
Unreported token usage on old HTTP failures remains unknown, not asserted zero.

The recovery launcher supplies the endpoint and existing environment credential
without modifying the shared client. It separately hashes this amendment and
the launcher; the original source hashes continue to guard tasks and scoring.
The same fixed 120-cell block boundaries are used. This is an explicit service
recovery exception to the original no-resampling rule for completed failures;
it does not permit regeneration of any usable response or outcome-based changes.
