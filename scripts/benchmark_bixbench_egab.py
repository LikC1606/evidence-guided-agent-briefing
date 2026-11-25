"""Interactive Baseline vs Baseline + EGAB benchmark on FutureHouse/BixBench.

Evaluates multi-turn Python data exploration and analysis inside real BixBench
research data capsules (with all CapsuleNotebook solution files stripped) using
the benchmark's official objective string/range verifiers.

Both arms use the exact same Turn-0 prompt, model, tool definitions (`list_files`,
`read_preview`, `run_python`), sampling parameters, and turn budget.
`baseline-egab` adds only zero-leakage runtime evidence accounting and feedback:
- duplicate failed-script suppression
- file/column/format error diagnostics anchored to observed workspace files
- warning on silent empty stdout / NaN / 0-row outputs
- max-2 pre-final evidence checks (must run Python successfully, latest script
  clean, reported scalar matches Python stdout, probability/proportion bounds)
- optional excerpts of successful Python output in final-response guidance
"""

from __future__ import annotations

import argparse
import ast
import csv
from difflib import SequenceMatcher
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bixbench_tasks as bt  # noqa: E402
import benchmark_tool_intent as tool_intent  # noqa: E402
import source_binding_feedback  # noqa: E402
import output_evidence  # noqa: E402


def verify_bixbench(record: dict[str, Any], answer: str | None) -> bool:
    """Strict, unbiased verifier for BixBench range and string questions.

    Fixes reversed range tuples in metadata (e.g. ``(-0.064,-0.084)``) and
    eliminates substring false-positives (such as ``'0' in '105'``).
    """
    if answer is None:
        return False
    mode = record.get("eval_mode")
    ideal = str(record.get("ideal") or "").strip()
    ans = str(answer).strip()

    if mode == "range_verifier":
        bounds = ast.literal_eval(ideal)
        low = min(float(bounds[0]), float(bounds[1]))
        high = max(float(bounds[0]), float(bounds[1]))
        nums = re.findall(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?", ans)
        if not nums:
            return False
        value = float(nums[-1].replace(",", ""))
        return low <= value <= high

    if mode == "str_verifier":
        norm_a = re.sub(r"\s+", " ", ans).strip().strip("`\"'.").lower()
        norm_w = re.sub(r"\s+", " ", ideal).strip().strip("`\"'.").lower()
        if norm_a == norm_w:
            return True
        # Compare comma-normalized and percentage-normalized numeric equivalents
        clean_a = norm_a.replace(",", "")
        clean_w = norm_w.replace(",", "")
        if clean_a == clean_w:
            return True
        if clean_w.endswith("%") and clean_a.endswith("%"):
            try:
                return abs(float(clean_a[:-1]) - float(clean_w[:-1])) <= 1e-6
            except ValueError:
                pass
        try:
            return abs(float(clean_a) - float(clean_w)) <= 1e-9
        except ValueError:
            pass
        # Allow exact word-boundary phrase containment only for concise affirmative answers (>= 4 chars)
        # Reject hedging/refusals or multi-option lists such as "CD4, CD8, CD14, or CD19 cannot be determined"
        if any(c.isalpha() for c in norm_w) and len(norm_w) >= 4:
            refusal_markers = ("cannot", "unable", "impossible", "not found", "missing", "insufficient", "unknown", "none of")
            if not any(m in norm_a for m in refusal_markers) and " or " not in norm_a and len(norm_a) <= max(len(norm_w) + 20, int(2.0 * len(norm_w))):
                if re.search(rf"(?<![a-z0-9]){re.escape(norm_w)}(?![a-z0-9])", norm_a):
                    return True
        return False

    return False

BIXBENCH_DIR = Path("/data/lzh/downloads/BixBench")
DEFAULT_PYTHON_BIN = "/data/lzh/workspace/venvs/bixbench/bin/python"
ARMS = ("baseline", "baseline-egab")

SYSTEM_PROMPT = (
    "You are an interactive scientific data analyst solving bioinformatics questions "
    "in a local workspace containing the dataset files.\n"
    "You have three tools: list_files, read_preview, and run_python.\n"
    "Always inspect the actual files, verify column names, types, filters, missing values, "
    "and units before computing, execute Python to get exact numbers, and print intermediate values.\n"
    "When finished, respond with your final explanation ending in a standalone line:\n"
    "ANSWER: <value>\n"
    "Match the exact format, rounding, and units asked for in the question."
)

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and sizes (in bytes) inside the capsule data workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subdir": {
                        "type": "string",
                        "description": "Relative subdirectory to inspect (default '.').",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_preview",
            "description": "Preview a file safely (first lines of text/CSV/TSV/GMT, or Excel sheets and top rows, or h5ad obs/var).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative file path returned by list_files.",
                    },
                    "max_lines": {
                        "type": "integer",
                        "description": "Maximum lines/rows to preview (default 15, max 40).",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute a self-contained Python 3 script in the workspace root (cwd contains the data files) and return stdout/stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Complete Python script to run.",
                    }
                },
                "required": ["code"],
            },
        },
    },
]

_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_NUM_RE = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?")


def load_clean_bixbench_tasks(
    bix_dir: Path = BIXBENCH_DIR,
    exclude_rds: bool = True,
) -> list[dict[str, Any]]:
    jsonl_path = bix_dir / "BixBench.jsonl"
    ext_dir = bix_dir / "extracted_clean"
    rows = [json.loads(line) for line in jsonl_path.open(encoding="utf-8") if line.strip()]
    rds_caps: set[str] = set()
    if exclude_rds and ext_dir.exists():
        rds_caps = {p.relative_to(ext_dir).parts[0] + ".zip" for p in ext_dir.rglob("*.rds")}

    out: list[dict[str, Any]] = []
    for r in rows:
        if r.get("eval_mode") not in bt.OBJECTIVE_MODES:
            continue
        if not bt.python_feasible(r):
            continue
        cap = r.get("data_folder") or ""
        if exclude_rds and cap in rds_caps:
            continue
        cap_dir = ext_dir / cap.replace(".zip", "")
        if not cap_dir.exists():
            continue
        item = dict(r)
        item["_capsule_dir"] = str(cap_dir)
        out.append(item)
    return out


_STRUCTURED_BINARY_PREVIEW = """
import json

def encoded():
    return json.dumps(out, default=str, separators=(',', ':'))

def append_within(items, value, cap):
    items.append(value)
    if len(encoded()) > cap:
        items.pop()
        return False
    return True

if p.lower().endswith('.h5ad'):
    import anndata as ad
    data = ad.read_h5ad(p, backed='r')
    try:
        out = {'shape': list(data.shape), 'obs_cols': [], 'var_cols': [], 'obs_head': []}
        for key, columns in [('obs_cols', data.obs.columns), ('var_cols', data.var.columns)]:
            out[key + '_total'] = len(columns)
            for column in columns:
                if not append_within(out[key], str(column), 2500):
                    break
        head = data.obs.iloc[:min(n, 5), :len(out['obs_cols'])].astype(str)
        for row in head.to_dict(orient='records'):
            if not append_within(out['obs_head'], row, 3400):
                break
    finally:
        data.file.close()
else:
    import pandas as pd
    with pd.ExcelFile(p) as workbook:
        out = {'sheets': [], 'sheets_total': len(workbook.sheet_names), 'previews': {}}
        for sheet in workbook.sheet_names:
            if not append_within(out['sheets'], sheet, 700):
                break
        for sheet in out['sheets'][:3]:
            out['previews'][sheet] = {'columns': [], 'columns_total': 0, 'rows': []}
        frames = {}
        for sheet, preview in out['previews'].items():
            frame = frames[sheet] = workbook.parse(sheet, nrows=min(n, 5))
            preview['columns_total'] = len(frame.columns)
            for column in frame.columns:
                if not append_within(preview['columns'], str(column), 2500):
                    break
        for sheet, frame in frames.items():
            preview = out['previews'][sheet]
            for values in frame.iloc[:, :len(preview['columns'])].itertuples(index=False, name=None):
                row = [str(cell)[:96] for cell in values]
                if not append_within(preview['rows'], row, 3400):
                    break
print(encoded())
"""


class CapsuleWorkspace:
    """Isolated scratch directory with symlinks to read-only capsule data files."""

    def __init__(self, capsule_dir: Path, python_bin: str, *, structured_table_previews: bool = False) -> None:
        self.capsule_dir = capsule_dir
        self.python_bin = python_bin
        self.structured_table_previews = structured_table_previews
        self._tmp = tempfile.TemporaryDirectory(prefix="bixbench-ep-")
        self._script_tmp = tempfile.TemporaryDirectory(prefix="bixbench-run-")
        self.workdir = Path(self._tmp.name)
        self.file_map: list[tuple[str, int]] = []

        # Flatten one redundant CapsuleData-<uuid> wrapper level if present, matching notebook cwd
        src_root = capsule_dir
        children = [c for c in capsule_dir.iterdir()]
        if len(children) == 1 and children[0].is_dir() and children[0].name.startswith("CapsuleData"):
            src_root = children[0]
        self.src_root = src_root

        for entry in sorted(src_root.rglob("*")):
            if "notebook" in entry.name.lower() or entry.suffix.lower() == ".ipynb":
                continue
            rel = entry.relative_to(src_root)
            dest = self.workdir / rel
            if entry.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(entry, dest)
                self.file_map.append((str(rel), entry.stat().st_size))

    def close(self) -> None:
        self._tmp.cleanup()
        self._script_tmp.cleanup()

    def _resolve_safe(self, rel_path: str) -> Path:
        root = Path(os.path.abspath(self.workdir))
        cand = Path(os.path.abspath(root / rel_path))
        if cand != root and root not in cand.parents:
            raise ValueError(f"Path escapes workspace: {rel_path}")
        if cand.exists() or cand.is_symlink():
            real_cand = cand.resolve()
            real_root = self.workdir.resolve()
            real_src = self.src_root.resolve()
            if (
                real_cand != real_root
                and real_root not in real_cand.parents
                and real_cand != real_src
                and real_src not in real_cand.parents
            ):
                raise ValueError(f"Symlink escapes workspace: {rel_path}")
        return cand

    def list_files(self, subdir: str = ".") -> str:
        sub_raw = (subdir or ".").strip()
        try:
            target = self._resolve_safe(sub_raw)
        except ValueError as exc:
            return json.dumps({"error": str(exc)})
        if not target.exists():
            return json.dumps({"error": f"Directory not found: {subdir}"})
        sub_rel = Path(os.path.abspath(target)).relative_to(Path(os.path.abspath(self.workdir))).as_posix()
        items = []
        for rel, sz in self.file_map:
            rel_posix = Path(rel).as_posix()
            if sub_rel == "." or rel_posix == sub_rel or rel_posix.startswith(sub_rel + "/"):
                items.append({"path": rel_posix, "bytes": sz})
        if len(items) > 120:
            return json.dumps({"total_files": len(items), "files": items[:120], "truncated": True})
        return json.dumps({"total_files": len(items), "files": items})

    def read_preview(self, path: str, max_lines: int = 15) -> str:
        n_lines = max(1, min(int(max_lines or 15), 40))
        try:
            target = self._resolve_safe(path)
        except ValueError as exc:
            return json.dumps({"error": str(exc)})
        if not target.exists() or not target.is_file():
            return json.dumps({"error": f"File not found: {path}"})
        suf = target.suffix.lower()
        if suf in (".xlsx", ".xls", ".h5ad"):
            if self.structured_table_previews:
                relative = target.relative_to(self.workdir.absolute()).as_posix()
                result = json.loads(self.run_python(
                    f"p = {relative!r}\nn = {n_lines}\n" + _STRUCTURED_BINARY_PREVIEW, timeout=20,
                ))
                if result["returncode"] != 0:
                    stderr = result["stderr"].strip()
                    return json.dumps({"path": path, "error": "Table preview failed", "detail": stderr[-400:]})
                try:
                    preview = json.loads(result["stdout"])
                except json.JSONDecodeError:
                    return json.dumps({"path": path, "error": "Table preview returned invalid JSON"})
                return json.dumps({"path": path, **preview}, ensure_ascii=False, separators=(",", ":"))
            code = (
                "import json\n"
                f"p = {target.relative_to(self.workdir.absolute()).as_posix()!r}\n"
                f"n = {n_lines}\n"
                "if p.endswith('.h5ad'):\n"
                "    import anndata as ad\n"
                "    a = ad.read_h5ad(p, backed='r')\n"
                "    print(json.dumps({'shape': list(a.shape), 'obs_cols': list(a.obs.columns)[:30], 'var_cols': list(a.var.columns)[:30], 'obs_head': a.obs.head(min(n,5)).to_dict(orient='records')}, default=str))\n"
                "else:\n"
                "    import pandas as pd\n"
                "    xl = pd.ExcelFile(p)\n"
                "    out = {'sheets': xl.sheet_names, 'previews': {}}\n"
                "    for sh in xl.sheet_names[:3]:\n"
                "        df = xl.parse(sh, nrows=n)\n"
                "        out['previews'][sh] = {'columns': [str(c) for c in df.columns], 'rows': df.head(n).astype(str).to_dict(orient='records')}\n"
                "    print(json.dumps(out, default=str)[:3500])\n"
            )
            res = self.run_python(code, timeout=20)
            return res if res else json.dumps({"error": "Empty preview"})
        lines: list[str] = []
        header_truncated = False
        try:
            with target.open("r", encoding="utf-8", errors="replace") as f:
                for idx, line in enumerate(f):
                    if idx >= n_lines:
                        break
                    text = line.rstrip("\n")
                    limit = 1600 if self.structured_table_previews and idx == 0 and suf in (".csv", ".tsv") else 400
                    if limit > 400 and len(text) > limit:
                        header_truncated = True
                    lines.append(text[:limit])
        except Exception as exc:
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})
        preview = {"path": path, "lines": lines}
        if header_truncated:
            preview["header_truncated"] = True
        return json.dumps(preview, ensure_ascii=False)

    def run_python(self, code: str, timeout: int = 45) -> str:
        script_path = Path(self._script_tmp.name) / "_agent_run.py"
        script_path.write_text(code, encoding="utf-8")
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "0"
        env["MPLBACKEND"] = "Agg"
        try:
            proc = subprocess.run(
                [self.python_bin, str(script_path)],
                cwd=str(self.workdir),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            payload = {
                "returncode": proc.returncode,
                "stdout": proc.stdout[-3500:],
                "stderr": proc.stderr[-2000:],
            }
        except subprocess.TimeoutExpired:
            payload = {"returncode": -1, "stdout": "", "stderr": f"TimeoutExpired after {timeout}s"}
        except Exception as exc:
            payload = {"returncode": -1, "stdout": "", "stderr": f"{type(exc).__name__}: {exc}"}
        return json.dumps(payload, ensure_ascii=False)


def _extract_floats(text: str) -> list[float]:
    vals: list[float] = []
    for m in _NUM_RE.findall(text or ""):
        try:
            v = float(m.replace(",", ""))
            if math.isfinite(v):
                vals.append(v)
        except ValueError:
            continue
    return vals


def _float_matches_any(val: float, candidates: list[float]) -> bool:
    for c in candidates:
        if math.isclose(val, c, rel_tol=5e-3, abs_tol=1e-6):
            return True
        if c != 0 and (math.isclose(val, c * 100.0, rel_tol=5e-3, abs_tol=1e-4) or math.isclose(val * 100.0, c, rel_tol=5e-3, abs_tol=1e-4)):
            return True
    # Also permit small integers often used as rounding/counts only if directly printed
    return False


class BixBenchEvidenceAdviser:
    """Zero-leakage EGAB runtime evidence ledger and sanity checker for BixBench."""

    def __init__(
        self, question: str, *, grounded_schema_feedback: bool = False, deduplicate_schema_feedback: bool = False,
        final_evidence_handoff: bool = False, exact_label_feedback: bool = False,
        cite_file_location: bool = False,
    ) -> None:
        self.question = question
        self.grounded_schema_feedback = grounded_schema_feedback
        self.deduplicate_schema_feedback = deduplicate_schema_feedback
        self.final_evidence_handoff = final_evidence_handoff
        self.exact_label_feedback = exact_label_feedback
        self.cite_file_location = cite_file_location
        self.source_bindings = source_binding_feedback.SourceBindings()
        self.file_location_hints = 0
        self.preview_sources: dict[str, str] = {}
        self.recent_stdout: list[tuple[str, str]] = []
        self.emitted_schema_notes: set[str] = set()
        self.records: list[dict[str, Any]] = []
        self.seen_calls: dict[tuple[str, str], tuple[str, bool]] = {}
        self.known_files: list[str] = []
        self.preview_headers: dict[str, list[tuple[str, list[str]]]] = {}
        self.schema_feedback_emitted = 0
        self.successful_runs = 0
        self.last_run_ok: bool | None = None
        self.executed_numbers: list[float] = []
        self.advisories_emitted = 0
        self.reviews_used = 0
        self.fired_review_kinds: set[str] = set()

    def _remember_preview(self, path: str, payload: dict[str, Any]) -> None:
        suffix = Path(path).suffix.lower()
        lines = payload.get("lines")
        if suffix in (".csv", ".tsv") and lines:
            rows = csv.reader(lines[:1], delimiter="\t" if suffix == ".tsv" else ",")
            columns = next(rows, [])
            if len(columns) > 1:
                self.preview_headers[path] = [("", columns)]
        elif suffix in (".xls", ".xlsx"):
            try:
                workbook = json.loads(payload["stdout"]) if payload.get("stdout") else payload
            except json.JSONDecodeError:
                return  # Wide previews can exceed the output cap.
            headers = [(sheet, table["columns"]) for sheet, table in workbook.get("previews", {}).items()]
            if headers:
                self.preview_headers[path] = headers

    def _schema_note(self, code: str, stderr: str) -> str | None:
        if not self.preview_headers:
            return None
        try:
            nodes = ast.walk(ast.parse(code))
            literals = {node.value for node in nodes if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        except SyntaxError:
            return None
        matches = [(path, headers) for path, headers in self.preview_headers.items() if path in literals]
        if not matches:
            return None
        key = stderr.rstrip().splitlines()[-1].partition("KeyError:")[2].strip("' \"")
        normalized_key = re.sub(r"[\W_]+", "", key.casefold())

        def label_similarity(label: str) -> float:
            normalized_label = re.sub(r"[\W_]+", "", label.casefold())
            return SequenceMatcher(None, normalized_key, normalized_label).ratio()

        observations: list[str] = []
        for path, headers in matches[:2]:
            for sheet, columns in headers[:2]:
                ordered = sorted(columns, key=label_similarity, reverse=True)
                nearby = ", ".join(repr(label) for label in ordered[:8] if label and len(label) <= 100)
                if nearby:
                    source = f"{path!r} sheet {sheet!r}" if sheet else repr(path)
                    observations.append(f"{source} preview labels include {nearby}.")
        if observations:
            return " ".join(observations) + " Check the exact labels before retrying the failed lookup."
        return None

    def observe_call(self, tool_name: str, raw_args: Any, result_json: str) -> str | None:
        eid = f"E{len(self.records) + 1}"
        try:
            parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            if not isinstance(parsed, dict):
                parsed = {"raw": str(parsed)}
            canon = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
        except Exception:
            parsed = {}
            canon = str(raw_args)

        try:
            payload = json.loads(result_json)
        except Exception:
            payload = {"error": result_json}

        is_err = False
        if isinstance(payload, dict) and payload.get("error"):
            is_err = True
        elif tool_name == "run_python" and isinstance(payload, dict) and payload.get("returncode", 0) != 0:
            is_err = True

        sig = (tool_name, canon)
        prior = self.seen_calls.get(sig)
        self.records.append({"eid": eid, "tool": tool_name, "is_err": is_err})
        if sig not in self.seen_calls:
            self.seen_calls[sig] = (eid, is_err)

        notes: list[str] = []
        if prior is not None:
            peid, perr = prior
            if perr:
                notes.append(f"Duplicate of failed {peid}; adjust arguments or code instead of repeating.")
            elif tool_name in ("list_files", "read_preview"):
                notes.append(f"Identical read to {peid}; proceed using already observed output.")

        if tool_name == "list_files" and not is_err and isinstance(payload, dict):
            listed = [str(f["path"]) for f in (payload.get("files") or []) if isinstance(f, dict) and "path" in f]
            self.known_files = list(dict.fromkeys(self.known_files + listed)) if self.grounded_schema_feedback else listed
            if self.cite_file_location:
                for location in listed:
                    self.source_bindings.remember(PurePosixPath(location).name, location, ref=eid)

        location_note = None
        if self.cite_file_location and tool_name == "read_preview" and is_err:
            location_note = self._file_location_note(parsed.get("path"), payload)
            if location_note:
                notes.append(location_note)
        if (self.grounded_schema_feedback or self.exact_label_feedback) and tool_name == "read_preview" and isinstance(payload, dict):
            path = str(parsed.get("path", ""))
            if not is_err and payload.get("returncode", 0) == 0:
                if self.exact_label_feedback:
                    self.preview_headers.pop(path, None)
                    self.preview_sources.pop(path, None)
                self._remember_preview(path, payload)
                if path in self.preview_headers:
                    self.preview_sources[path] = eid
            elif not location_note and self.grounded_schema_feedback and path and str(payload.get("error", "")).startswith("File not found:"):
                basename = re.sub(r"[\s_-]+", "", Path(path).name.casefold())
                matches = [p for p in self.known_files if re.sub(r"[\s_-]+", "", Path(p).name.casefold()) == basename]
                if matches:
                    self.schema_feedback_emitted += 1
                    notes.append(f"[{eid}] Compare the requested path with exact listed paths {matches[:3]!r}.")

        if tool_name == "run_python":
            # A script can move or remove workspace files, even if it later fails.
            self.source_bindings.clear()
        if tool_name == "run_python" and isinstance(payload, dict) and "returncode" in payload:
            stdout = str(payload.get("stdout", ""))
            stderr = str(payload.get("stderr", ""))
            if not is_err:
                self.successful_runs += 1
                self.last_run_ok = True
                self.executed_numbers.extend(_extract_floats(stdout))
                if self.final_evidence_handoff and stdout.strip():
                    trimmed = stdout.rstrip()
                    excerpt = "…" + trimmed[-300:] if len(trimmed) > 300 else trimmed
                    self.recent_stdout = (self.recent_stdout + [(eid, excerpt)])[-2:]
                if not stdout.strip():
                    notes.append(f"[{eid}] run_python exited 0 with empty stdout; print shapes, filters, and computed scalars explicitly.")
                elif re.search(r"\b(nan|empty dataframe|0 rows)\b", stdout, re.IGNORECASE):
                    notes.append(f"[{eid}] Warning: stdout shows NaN or empty table/rows; verify file format, column names, and filter conditions.")
            else:
                self.last_run_ok = False
                err_low = stderr.lower()
                if "filenotfounderror" in err_low or "no such file" in err_low:
                    if self.known_files:
                        notes.append(f"[{eid}] File not found. Observed workspace files: {self.known_files[:15]}.")
                    else:
                        notes.append(f"[{eid}] File not found. Call list_files() first to get exact filenames.")
                elif "keyerror" in err_low:
                    code = str(parsed.get("code", ""))
                    schema = self._column_error_note(code, stderr) if self.exact_label_feedback else None
                    if schema is None and self.grounded_schema_feedback:
                        schema = self._schema_note(code, stderr)
                    if schema:
                        if not self.deduplicate_schema_feedback or schema not in self.emitted_schema_notes:
                            self.emitted_schema_notes.add(schema)
                            self.schema_feedback_emitted += 1
                            notes.append(f"[{eid}] KeyError. {schema}")
                    else:
                        notes.append(f"[{eid}] KeyError on column/key lookup; print df.columns.tolist() and df.head(3) or call read_preview() before indexing.")
                elif "unicodedecodeerror" in err_low or "parsererror" in err_low or "excel" in err_low:
                    notes.append(f"[{eid}] Parse error; check separator (sep='\\t' vs ','), header row offset, or Excel sheet names via read_preview().")
                elif "nameerror" in err_low or "importerror" in err_low or "modulenotfounderror" in err_low:
                    notes.append(f"[{eid}] Runtime import/name error ({stderr.splitlines()[-1][:140] if stderr.splitlines() else 'unknown'}).")

        if not notes:
            return None
        self.advisories_emitted += 1
        return "[EGAB Adviser] " + " ".join(notes)

    def _file_location_note(self, requested: Any, receipt: Any) -> str | None:
        if self.file_location_hints or not isinstance(requested, str) or not requested:
            return None
        if not isinstance(receipt, dict) or receipt.get("error") != f"File not found: {requested}":
            return None
        path = PurePosixPath(requested)
        binding = self.source_bindings.resolve(path.name, str(path))
        if binding is None:
            return None
        listed, source_ref = binding
        candidate = PurePosixPath(listed)
        if candidate == path or candidate.is_absolute() or ".." in candidate.parts:
            return None
        self.file_location_hints += 1
        return (
            f"File listing [{source_ref}] returned {listed!r}. "
            "If this is the file you intended, use that workspace-relative path in read_preview."
        )

    def _column_error_note(self, code: str, stderr: str) -> str | None:
        line = stderr.rstrip().splitlines()[-1]
        if not line.startswith("KeyError: "):
            return None
        try:
            key = ast.literal_eval(line.removeprefix("KeyError: "))
            if not isinstance(key, str) or not key.strip() or len(key) > 140:
                return None
            literals = {
                node.value for node in ast.walk(ast.parse(code))
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            }
        except (ValueError, SyntaxError):
            return None
        normalized = re.sub(r"[\W_]+", "", key.casefold())
        if key in literals and normalized:
            matches = [
                (path, sheet, label)
                for path, headers in self.preview_headers.items() if path in literals
                for sheet, columns in headers
                for label in columns if re.sub(r"[\W_]+", "", label.casefold()) == normalized
            ]
            if len(matches) == 1 and matches[0][2] != key:
                path, sheet, label = matches[0]
                location = f"{path!r} sheet {sheet!r}" if sheet else repr(path)
                return f"{self.preview_sources[path]} shows column {label!r} in {location}. Check whether it is the intended column."
        if "/pandas/" in stderr:
            return (
                f"Pandas could not locate label {key!r}. "
                "Check the actual columns or index of the object at the failing line before changing the analysis."
            )
        return None

    def _stdout_evidence(self) -> str:
        if not self.recent_stdout:
            return ""
        observations = "\n".join(f"[{eid}] {json.dumps(out, ensure_ascii=False)}" for eid, out in self.recent_stdout)
        return "\nRecent excerpts from successful run_python calls. Check that they answer the question:\n" + observations

    def final_turn_prompt(self) -> str:
        if self.final_evidence_handoff:
            return (
                "[EGAB] Give the final response using the observed results. "
                "Return one line ANSWER: <value> with the requested units and rounding when supported. "
                "If the available evidence does not establish the answer, say so briefly."
                + self._stdout_evidence()
            )
        return (
            "[EGAB] This is the final response. Use the results already available. "
            "Give the requested value with the requested units and rounding on a standalone "
            "ANSWER: line. If the evidence is insufficient, say so briefly."
        )

    def review_before_final(self, final_text: str, *, step: int, max_steps: int) -> str | None:
        if self.reviews_used >= 2 or step >= max_steps - 1:
            return None

        ans = bt.parse_answer("", final_text)
        if self.successful_runs == 0 and "no_exec" not in self.fired_review_kinds:
            self.reviews_used += 1
            self.advisories_emitted += 1
            self.fired_review_kinds.add("no_exec")
            return "[EGAB Pre-Final Check] No run_python calculation has succeeded yet. Inspect the data files and compute the answer programmatically before reporting ANSWER."

        if self.last_run_ok is False and "last_failed" not in self.fired_review_kinds:
            self.reviews_used += 1
            self.advisories_emitted += 1
            self.fired_review_kinds.add("last_failed")
            if self.recent_stdout:
                return (
                    "[EGAB Pre-Final Check] Your latest run_python call failed. "
                    "Check whether an earlier successful run already answers the question. "
                    "If more evidence is needed, fix the error and verify the calculation."
                    + self._stdout_evidence()
                )
            return "[EGAB Pre-Final Check] Your latest run_python call failed. Fix the error and run a passing verification script before reporting ANSWER."

        if ans is None and "missing_answer" not in self.fired_review_kinds:
            self.reviews_used += 1
            self.advisories_emitted += 1
            self.fired_review_kinds.add("missing_answer")
            return (
                "[EGAB Pre-Final Check] Final reply lacks an explicit `ANSWER: <value>` line. "
                "Verify your result in Python if needed and conclude with `ANSWER: <value>`."
                + self._stdout_evidence()
            )

        # Check scalar grounding & statistical probability/proportion bounds
        if ans is not None:
            parsed_nums = _extract_floats(ans)
            # Only apply strict numeric grounding if ANSWER itself is purely/primarily a number
            is_single_number = bool(re.fullmatch(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?%?", ans.strip()))
            if is_single_number and len(parsed_nums) == 1:
                val = parsed_nums[0]
                qlow = self.question.lower()
                if any(k in qlow for k in ("p-value", "pvalue", "p value", "proportion of", "fraction of")) and (val < 0.0 or val > 1.0):
                    if "prob_bounds" not in self.fired_review_kinds:
                        self.reviews_used += 1
                        self.advisories_emitted += 1
                        self.fired_review_kinds.add("prob_bounds")
                        return f"[EGAB Pre-Final Check] The question asks for a p-value/proportion (must lie in [0, 1]), but reported ANSWER={ans}. Re-check scale/statistic in Python."
                if self.executed_numbers and not _float_matches_any(val, self.executed_numbers) and "num_mismatch" not in self.fired_review_kinds:
                    self.reviews_used += 1
                    self.advisories_emitted += 1
                    self.fired_review_kinds.add("num_mismatch")
                    if self.recent_stdout:
                        return (
                            f"[EGAB Pre-Final Check] Reported ANSWER ({ans}) does not match the executed numbers. "
                            "Check which result answers the question and verify units and rounding."
                            + self._stdout_evidence()
                        )
                    recent = [round(x, 6) for x in self.executed_numbers[-8:]]
                    return f"[EGAB Pre-Final Check] Reported ANSWER ({ans}) does not appear among recent run_python outputs {recent}. Re-verify calculations and rounding in Python."

        return None


def _chat_completion(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    *,
    max_tokens: int,
    temperature: float,
    seed: int,
    tool_choice: str = "auto",
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "tool_choice": tool_choice,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "seed": seed,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    with _NO_PROXY_OPENER.open(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_episode(
    record: dict[str, Any],
    *,
    arm: str,
    base_url: str,
    model: str,
    python_bin: str,
    max_turns: int,
    max_tokens: int,
    temperature: float,
    seed: int,
    reserve_final_turn: bool = False,
    repair_tool_intent: bool = False,
    grounded_schema_feedback: bool = False,
    deduplicate_schema_feedback: bool = False,
    structured_table_previews: bool = False,
    final_evidence_handoff: bool = False,
    exact_label_feedback: bool = False,
    cite_file_location: bool = False,
    cite_silent_output: bool = False,
) -> dict[str, Any]:
    t0 = time.time()
    ws = CapsuleWorkspace(
        Path(record["_capsule_dir"]), python_bin=python_bin,
        structured_table_previews=structured_table_previews and arm == "baseline-egab",
    )
    adviser = BixBenchEvidenceAdviser(
        record["question"], grounded_schema_feedback=grounded_schema_feedback,
        deduplicate_schema_feedback=deduplicate_schema_feedback,
        final_evidence_handoff=final_evidence_handoff,
        exact_label_feedback=exact_label_feedback,
        cite_file_location=cite_file_location,
    ) if arm == "baseline-egab" else None
    user_msg = (
        f"Question:\n{record['question']}\n\n"
        "The current workspace contains the research capsule files. "
        "Inspect the files, run Python analyses, and conclude with a final line `ANSWER: <value>`."
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_msg},
    ]
    prompt_toks = 0
    comp_toks = 0
    tool_calls_count = 0
    tool_errors_count = 0
    python_runs = 0
    python_successes = 0
    model_error: str | None = None
    final_text = ""
    final_turn_reserved = False
    cited_silent_output = False
    recovered_text_calls: list[dict[str, Any]] = []

    try:
        for step in range(max_turns):
            final_turn_reserved = adviser is not None and reserve_final_turn and 0 < step == max_turns - 1
            if final_turn_reserved:
                messages.append({"role": "user", "content": adviser.final_turn_prompt()})
            try:
                resp = _chat_completion(
                    base_url,
                    model,
                    messages,
                    TOOLS,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    seed=seed,
                    tool_choice="none" if final_turn_reserved else "auto",
                )
            except Exception as exc:
                model_error = f"{type(exc).__name__}: {exc}"
                break

            usage = resp.get("usage") or {}
            prompt_toks += int(usage.get("prompt_tokens", 0))
            comp_toks += int(usage.get("completion_tokens", 0))
            choice = (resp.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            content = msg.get("content") or ""
            tcalls = msg.get("tool_calls") or []
            if adviser is not None and repair_tool_intent and not final_turn_reserved and not tcalls:
                recovered = tool_intent.unparsed_tool_call(
                    content, TOOLS, call_id=f"call_egab_{step}", allow_flat_arguments=True
                )
                if recovered is not None:
                    recovered_text_calls.append({"step": step, "content": content})
                    tcalls = [recovered]
                    content = ""

            assistant_msg: dict[str, Any] = {"role": "assistant", "content": content}
            if tcalls:
                assistant_msg["tool_calls"] = tcalls
            messages.append(assistant_msg)
            if final_turn_reserved:
                final_text = content
                break

            if not tcalls:
                if adviser is not None:
                    rev = adviser.review_before_final(content, step=step, max_steps=max_turns)
                    if rev is not None:
                        messages.append({"role": "user", "content": rev})
                        continue
                final_text = content
                break

            for tc in tcalls:
                tc_id = tc.get("id") or f"call_{tool_calls_count}"
                fn = (tc.get("function") or {}).get("name", "")
                raw_args = (tc.get("function") or {}).get("arguments", "{}")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except Exception:
                    args = {}
                if not isinstance(args, dict):
                    args = {}

                tool_calls_count += 1
                try:
                    if fn == "list_files":
                        res_str = ws.list_files(str(args.get("subdir") or "."))
                    elif fn == "read_preview":
                        try:
                            ml = int(args.get("max_lines") or 15)
                        except (TypeError, ValueError):
                            ml = 15
                        res_str = ws.read_preview(str(args.get("path") or ""), ml)
                    elif fn == "run_python":
                        python_runs += 1
                        res_str = ws.run_python(str(args.get("code") or ""), timeout=30)
                        p = json.loads(res_str)
                        if p.get("returncode", 1) == 0:
                            python_successes += 1
                        else:
                            tool_errors_count += 1
                    else:
                        tool_errors_count += 1
                        res_str = json.dumps({"error": f"Unknown tool: {fn}"})
                except Exception as exc:
                    tool_errors_count += 1
                    res_str = json.dumps({"error": f"{type(exc).__name__}: {exc}"})

                if fn != "run_python" and '"error":' in res_str:
                    tool_errors_count += 1

                if adviser is not None:
                    note = adviser.observe_call(fn, raw_args, res_str)
                    if note:
                        res_str = res_str + "\n" + note

                if (adviser is not None and cite_silent_output and not cited_silent_output
                        and fn == "run_python" and step + 1 < max_turns - int(reserve_final_turn)):
                    evidence = output_evidence.output_note(
                        args.get("code"), res_str, ref=f"Receipt {len(messages) + 1}")
                    if evidence:
                        res_str += "\n" + evidence
                        cited_silent_output = True

                messages.append({"role": "tool", "tool_call_id": tc_id, "name": fn, "content": res_str})
        else:
            final_text = messages[-1].get("content") or ""
    finally:
        ws.close()

    parsed = bt.parse_answer("", final_text)
    correct = bool(verify_bixbench(record, parsed)) if parsed is not None else False
    return {
        "question_id": record["question_id"],
        "short_id": record.get("short_id"),
        "eval_mode": record["eval_mode"],
        "categories": record.get("categories", ""),
        "data_folder": record.get("data_folder", ""),
        "arm": arm,
        "correct": correct,
        "parsed_answer": parsed,
        "final_text": final_text,
        "model_error": model_error,
        "tool_calls": tool_calls_count,
        "tool_errors": tool_errors_count,
        "python_runs": python_runs,
        "python_successes": python_successes,
        "prompt_tokens": prompt_toks,
        "completion_tokens": comp_toks,
        "total_tokens": prompt_toks + comp_toks,
        "elapsed_s": round(time.time() - t0, 2),
        "adviser_stats": (
            {"advisories_emitted": adviser.advisories_emitted, "reviews_used": adviser.reviews_used}
            if adviser is not None
            else {"advisories_emitted": 0, "reviews_used": 0}
        ),
        "messages": messages,
        "final_turn_reserved": final_turn_reserved,
        "recovered_text_calls": recovered_text_calls,
        "schema_feedback_emitted": adviser.schema_feedback_emitted if adviser is not None else 0,
        "file_location_hints": adviser.file_location_hints if adviser is not None else 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:18879/v1")
    ap.add_argument("--model", default="qwen2.5-7b-instruct")
    ap.add_argument("--python-bin", default=DEFAULT_PYTHON_BIN)
    ap.add_argument("--arms", nargs="+", default=list(ARMS), choices=list(ARMS))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--max-turns", type=int, default=10)
    ap.add_argument("--max-tokens", type=int, default=1536)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--reserve-final-turn", action="store_true")
    ap.add_argument("--repair-tool-intent", action="store_true")
    ap.add_argument("--grounded-schema-feedback", action="store_true")
    ap.add_argument("--deduplicate-schema-feedback", action="store_true")
    ap.add_argument("--structured-table-previews", action="store_true")
    ap.add_argument("--final-evidence-handoff", action="store_true")
    ap.add_argument("--exact-label-feedback", action="store_true")
    ap.add_argument("--cite-file-location", action="store_true",
                    help="Cite an observed exact path after a preview fails to find the file.")
    ap.add_argument("--cite-silent-output", action="store_true",
                    help="Cite a trailing Python expression after a successful run with empty stdout.")
    args = ap.parse_args()
    if args.deduplicate_schema_feedback and not args.grounded_schema_feedback:
        ap.error("--deduplicate-schema-feedback requires --grounded-schema-feedback")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    tasks = load_clean_bixbench_tasks()
    if args.stride > 1:
        tasks = tasks[:: args.stride]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    summary: dict[str, Any] = {
        "meta": {
            "benchmark": "FutureHouse/BixBench (clean Python-native objective subset)",
            "n_tasks": len(tasks),
            "n_capsules": len({r["data_folder"] for r in tasks}),
            "model": args.model,
            "arms": args.arms,
            "max_turns": args.max_turns,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "seed": args.seed,
            "reserve_final_turn": args.reserve_final_turn,
            "repair_tool_intent": args.repair_tool_intent,
            "grounded_schema_feedback": args.grounded_schema_feedback,
            "deduplicate_schema_feedback": args.deduplicate_schema_feedback,
            "structured_table_previews": args.structured_table_previews,
            "final_evidence_handoff": args.final_evidence_handoff,
            "exact_label_feedback": args.exact_label_feedback,
            "cite_file_location": args.cite_file_location,
            "cite_silent_output": args.cite_silent_output,
        },
        "arms": {},
    }

    lock = threading.Lock()
    for arm in args.arms:
        out_path = args.out_dir / f"{arm}.jsonl"
        cached: dict[str, dict[str, Any]] = {}
        if out_path.exists():
            for line in out_path.open(encoding="utf-8"):
                if line.strip():
                    rec = json.loads(line)
                    cached[rec["question_id"]] = rec
        pending = [t for t in tasks if t["question_id"] not in cached]
        print(f"[{arm}] running {len(pending)} BixBench tasks (cached: {len(cached)})...", flush=True)

        rows = list(cached.values())
        with out_path.open("a", encoding="utf-8") as fh:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futs = {
                    pool.submit(
                        run_episode,
                        t,
                        arm=arm,
                        base_url=args.base_url,
                        model=args.model,
                        python_bin=args.python_bin,
                        max_turns=args.max_turns,
                        max_tokens=args.max_tokens,
                        temperature=args.temperature,
                        seed=args.seed,
                        reserve_final_turn=args.reserve_final_turn,
                        repair_tool_intent=args.repair_tool_intent,
                        grounded_schema_feedback=args.grounded_schema_feedback,
                        deduplicate_schema_feedback=args.deduplicate_schema_feedback,
                        structured_table_previews=args.structured_table_previews,
                        final_evidence_handoff=args.final_evidence_handoff,
                        exact_label_feedback=args.exact_label_feedback,
                        cite_file_location=args.cite_file_location,
                        cite_silent_output=args.cite_silent_output,
                    ): t["question_id"]
                    for t in pending
                }
                done = len(rows)
                ok = sum(1 for r in rows if r["correct"])
                for fut in as_completed(futs):
                    qid = futs[fut]
                    try:
                        res = fut.result()
                    except Exception as exc:
                        print(f"  [{arm}] worker error on {qid}: {type(exc).__name__}: {exc}", flush=True)
                        res = {
                            "question_id": qid,
                            "short_id": None,
                            "eval_mode": "unknown",
                            "categories": "",
                            "data_folder": "",
                            "arm": arm,
                            "correct": False,
                            "parsed_answer": None,
                            "final_text": "",
                            "model_error": f"WorkerException: {type(exc).__name__}: {exc}",
                            "tool_calls": 0,
                            "tool_errors": 0,
                            "python_runs": 0,
                            "python_successes": 0,
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                            "total_tokens": 0,
                            "elapsed_s": 0.0,
                            "adviser_stats": {"advisories_emitted": 0, "reviews_used": 0},
                            "messages": [],
                        }
                    done += 1
                    ok += int(res["correct"])
                    with lock:
                        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
                        fh.flush()
                    rows.append(res)
                    if done % 15 == 0 or done == len(tasks):
                        print(f"  [{arm}] {done}/{len(tasks)} correct={ok}/{done} ({100*ok/done:.2f}%)", flush=True)

        n = len(rows)
        ok_tot = sum(1 for r in rows if r["correct"])
        summary["arms"][arm] = {
            "n": n,
            "correct": ok_tot,
            "rate": round(ok_tot / n, 4) if n else 0.0,
            "model_errors": sum(1 for r in rows if r.get("model_error")),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 2) if n else 0.0,
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 2) if n else 0.0,
            "mean_python_runs": round(sum(r["python_runs"] for r in rows) / n, 2) if n else 0.0,
            "mean_python_successes": round(sum(r["python_successes"] for r in rows) / n, 2) if n else 0.0,
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1) if n else 0.0,
        }

    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
