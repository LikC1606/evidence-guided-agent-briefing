#!/usr/bin/env python3
"""Patch MLAgentBench with EGAB mount and Codex-compatible OpenAI adapters."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


RUNNER_REL = Path("MLAgentBench") / "runner.py"
LLM_REL = Path("MLAgentBench") / "LLM.py"
POLICY_READ_HINT = "If `policy_ir.json` is mounted, read `policy_ir.json` after the primary brief before editing."

RUNNER_MARKERS = [
    "--egab-mount-dir",
    "def mount_egab_artifacts(args, env):",
    "def inject_egab_prompt_hint(env, mounted_files):",
    "Your next action must be `Read File`",
    POLICY_READ_HINT,
    "LangChainAgent = None",
]
LLM_MARKERS = [
    "def load_codex_openai_config():",
    "def load_openai_api_key():",
    "auth" + ".json",
    "client.responses.create",
    "client.chat.completions.create",
]
AUTH_JSON_FILENAME = "auth" + ".json"
OPENAI_KEY_ENV = "OPENAI" + "_API_KEY"

RUNNER_HELPERS = '''

def mount_egab_artifacts(args, env):
    mount_dir = getattr(args, "egab_mount_dir", None)
    if not mount_dir:
        return []
    source_dir = Path(mount_dir).expanduser().resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"EGAB mount dir not found: {source_dir}")
    manifest_path = source_dir / "mount_manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text())
        mount_files = manifest.get("mount_files", [])
    else:
        mount_files = [path.name for path in source_dir.iterdir() if path.is_file()]
    mounted_files = []
    target_root = Path(env.work_dir)
    for filename in mount_files:
        source = source_dir / filename
        target = target_root / filename
        if not source.is_file():
            raise FileNotFoundError(f"EGAB mount file not found: {source}")
        shutil.copy2(source, target)
        mounted_files.append(str(target))
    return mounted_files


def inject_egab_prompt_hint(env, mounted_files):
    filenames = [Path(path).name for path in mounted_files]
    primary_file = "agent_brief.md" if "agent_brief.md" in filenames else filenames[0]
    bullet_list = "\\n".join(f"- {filename}" for filename in filenames)
    hint = (
        "\\n\\nEGAB briefing artifacts are available in the current workspace:\\n"
        f"{bullet_list}\\n\\n"
        "Your next action must be `Read File` on the primary EGAB briefing artifact before listing files, editing code, or running scripts. "
        f"Use this exact first action target: `{primary_file}`. "
        "Use them as task-specific route guidance, constraints, and claim boundaries. "
        "If `policy_ir.json` is mounted, read `policy_ir.json` after the primary brief before editing. "
        "If policy_ir.json is present, treat it as the machine-checkable policy backing the brief. "
        "Do not treat the brief as proof of endpoint superiority; use it only to guide the search process."
    )
    env._research_problem = env.research_problem + hint

'''

RUNNER_MOUNT_BLOCK = '''        mounted_files = mount_egab_artifacts(args, env)
        if mounted_files:
            print("Mounted EGAB artifacts: ", mounted_files)
            inject_egab_prompt_hint(env, mounted_files)
'''

LANGCHAIN_OPTIONAL_BLOCK = '''try:
    from MLAgentBench.agents.agent_langchain import LangChainAgent
except Exception:
    LangChainAgent = None
    print("Failed to import LangChainAgent; install langchain dependencies if you want to use it.")
'''

LLM_HELPERS = '''

_OPENAI_CLIENT = None
_OPENAI_WIRE_API = None


def find_codex_dir():
    for root in [Path.cwd(), *Path.cwd().parents, Path.home()]:
        codex_dir = root / ".codex"
        if (codex_dir / "config.toml").is_file() or (codex_dir / "__AUTH_JSON_FILENAME__").is_file():
            return codex_dir
    return None


def load_codex_openai_config():
    codex_dir = find_codex_dir()
    config = {"base_url": os.environ.get("OPENAI_BASE_URL", ""), "wire_api": os.environ.get("OPENAI_WIRE_API", "")}
    if codex_dir is None:
        return config
    config_path = codex_dir / "config.toml"
    if config_path.is_file():
        payload = tomllib.loads(config_path.read_text())
        provider_name = payload.get("model_provider", "")
        provider = payload.get("model_providers", {}).get(provider_name, {})
        config["base_url"] = config["base_url"] or provider.get("base_url", "")
        config["wire_api"] = config["wire_api"] or provider.get("wire_api", "")
    return config


def load_openai_api_key():
    if os.environ.get("__OPENAI_KEY_ENV__"):
        return os.environ["__OPENAI_KEY_ENV__"]
    try:
        content = Path("openai_api_key.txt").read_text().strip()
        if ":" in content:
            return content.split(":", 1)[1]
        return content
    except Exception:
        pass
    codex_dir = find_codex_dir()
    if codex_dir is not None:
        auth_path = codex_dir / "__AUTH_JSON_FILENAME__"
        if auth_path.is_file():
            payload = json.loads(auth_path.read_text())
            key = payload.get("__OPENAI_KEY_ENV__", "")
            if key:
                return key
    return ""


def get_openai_client():
    global _OPENAI_CLIENT, _OPENAI_WIRE_API
    if _OPENAI_CLIENT is None:
        config = load_codex_openai_config()
        api_key = load_openai_api_key()
        client_kwargs = {"api_key": api_key}
        if config.get("base_url"):
            client_kwargs["base_url"] = config["base_url"]
        _OPENAI_CLIENT = OpenAI(**client_kwargs)
        _OPENAI_WIRE_API = config.get("wire_api") or "chat"
    return _OPENAI_CLIENT, _OPENAI_WIRE_API


def response_output_text(response):
    if hasattr(response, "output_text") and response.output_text:
        return response.output_text
    if hasattr(response, "output"):
        chunks = []
        for item in response.output:
            for content in getattr(item, "content", []) or []:
                text = getattr(content, "text", "")
                if text:
                    chunks.append(text)
        if chunks:
            return "\\n".join(chunks)
    return str(response)

'''.replace("__OPENAI_KEY_ENV__", OPENAI_KEY_ENV).replace("__AUTH_JSON_FILENAME__", AUTH_JSON_FILENAME)

OPENAI_FUNCTION = '''def complete_text_openai(prompt, stop_sequences=[], model="gpt-3.5-turbo", max_tokens_to_sample=500, temperature=0.2, log_file=None, **kwargs):
    """ Call the OpenAI API to complete a prompt."""
    client, wire_api = get_openai_client()
    if wire_api == "responses":
        request = {
            "model": model,
            "input": prompt,
            "max_output_tokens": max_tokens_to_sample,
        }
        try:
            response = client.responses.create(**{**request, "temperature": temperature})
        except Exception:
            response = client.responses.create(**request)
        completion = response_output_text(response)
    else:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=max_tokens_to_sample,
            stop=stop_sequences or None,
            **kwargs,
        )
        completion = response.choices[0].message.content
    if log_file is not None:
        log_to_file(log_file, prompt, completion, model, max_tokens_to_sample)
    return completion
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True, help="Path to the MLAgentBench repository root.")
    parser.add_argument("--check-only", action="store_true", help="Only verify that the EGAB patch is present.")
    return parser.parse_args()


def missing_markers(text: str, markers: list[str]) -> list[str]:
    return [marker for marker in markers if marker not in text]


def insert_import(text: str, import_line: str, after: str) -> str:
    if import_line in text:
        return text
    if after not in text:
        raise ValueError(f"cannot insert {import_line.strip()}: missing anchor {after.strip()}")
    return text.replace(after, after + import_line, 1)


def patch_runner(text: str) -> str:
    text = insert_import(text, "import json\n", "import argparse\n")
    text = insert_import(text, "import shutil\n", "import json\n")
    if "from pathlib import Path\n" not in text:
        text = insert_import(text, "from pathlib import Path\n", "import sys\n")

    if "LangChainAgent = None" not in text:
        langchain_line = "from MLAgentBench.agents.agent_langchain import LangChainAgent\n"
        if langchain_line not in text:
            raise ValueError("cannot patch LangChainAgent import: missing original import")
        text = text.replace(langchain_line, LANGCHAIN_OPTIONAL_BLOCK, 1)

    if "mounted_files = mount_egab_artifacts(args, env)" not in text:
        anchor = '        print("Read only files: ", env.read_only_files, file=sys.stderr)\n'
        if anchor not in text:
            raise ValueError("cannot insert EGAB mount block: missing read-only-files anchor")
        text = text.replace(anchor, anchor + RUNNER_MOUNT_BLOCK, 1)

    if "def mount_egab_artifacts(args, env):" not in text:
        anchor = '\nif __name__ == "__main__":\n'
        if anchor not in text:
            raise ValueError("cannot insert EGAB helper functions: missing main guard")
        text = text.replace(anchor, RUNNER_HELPERS + anchor, 1)

    if POLICY_READ_HINT not in text:
        anchor = "If policy_ir.json is present, treat it as the machine-checkable policy backing the brief. "
        if anchor not in text:
            raise ValueError("cannot upgrade EGAB prompt hint: missing policy_ir anchor")
        text = text.replace(anchor, POLICY_READ_HINT + " " + anchor, 1)

    if 'parser.add_argument("--egab-mount-dir"' not in text:
        anchor = '    parser.add_argument("--work-dir", type=str, default="./workspace", help="work dir")\n'
        if anchor not in text:
            raise ValueError("cannot insert --egab-mount-dir: missing --work-dir anchor")
        egab_arg = '    parser.add_argument("--egab-mount-dir", type=str, default="", help="optional directory containing EGAB arm artifacts to copy into the agent workspace")\n'
        text = text.replace(anchor, anchor + egab_arg, 1)

    if 'if args.agent_type == "LangChainAgent" and LangChainAgent is None:' not in text:
        anchor = "    run(getattr(sys.modules[__name__], args.agent_type), args)\n"
        if anchor not in text:
            raise ValueError("cannot insert LangChainAgent availability guard: missing run anchor")
        guard = (
            '    if args.agent_type == "LangChainAgent" and LangChainAgent is None:\n'
            '        raise SystemExit("LangChainAgent is unavailable; install langchain dependencies or choose a different --agent-type.")\n'
        )
        text = text.replace(anchor, guard + anchor, 1)
    return text


def patch_llm(text: str) -> str:
    text = insert_import(text, "import json\n", "import os\n")
    text = insert_import(text, "import tomllib\n", "import json\n")
    if "from pathlib import Path\n" not in text:
        if "from functools import partial\n" in text:
            text = insert_import(text, "from pathlib import Path\n", "from functools import partial\n")
        else:
            text = insert_import(text, "from pathlib import Path\n", "import tomllib\n")

    if "from openai import OpenAI" not in text:
        text = text.replace("    import openai\n", "    import openai\n    from openai import OpenAI\n", 1)

    if "def load_codex_openai_config():" not in text:
        anchor = "def complete_text_openai("
        if anchor not in text:
            raise ValueError("cannot insert OpenAI helpers: missing complete_text_openai")
        text = text.replace(anchor, LLM_HELPERS + anchor, 1)

    pattern = re.compile(
        r"def complete_text_openai\(.*?\n(?=\ndef complete_text\()",
        flags=re.DOTALL,
    )
    text, count = pattern.subn(OPENAI_FUNCTION, text, count=1)
    if count != 1:
        raise ValueError("cannot replace complete_text_openai function")
    return text


def check_repo(repo_root: Path) -> tuple[list[str], dict[str, list[str]]]:
    by_file: dict[str, list[str]] = {}
    findings: list[str] = []
    checks = {
        RUNNER_REL.as_posix(): RUNNER_MARKERS,
        LLM_REL.as_posix(): LLM_MARKERS,
    }
    for rel_text, markers in checks.items():
        path = repo_root / rel_text
        if not path.is_file():
            missing = [f"missing file: {rel_text}"]
        else:
            missing = missing_markers(path.read_text(encoding="utf-8"), markers)
        by_file[rel_text] = missing
        for marker in missing:
            findings.append(f"{rel_text}: missing EGAB patch marker: {marker}")
    return findings, by_file


def patch_repo(repo_root: Path) -> tuple[list[str], list[str]]:
    patched_files: list[str] = []
    findings: list[str] = []
    patchers = {
        RUNNER_REL: (RUNNER_MARKERS, patch_runner),
        LLM_REL: (LLM_MARKERS, patch_llm),
    }
    for rel_path, (markers, patcher) in patchers.items():
        path = repo_root / rel_path
        if not path.is_file():
            findings.append(f"{rel_path}: file not found")
            continue
        original = path.read_text(encoding="utf-8")
        if not missing_markers(original, markers):
            continue
        try:
            updated = patcher(original)
        except ValueError as exc:
            findings.append(f"{rel_path}: {exc}")
            continue
        remaining = missing_markers(updated, markers)
        if remaining:
            findings.extend(f"{rel_path}: marker still missing after patch: {marker}" for marker in remaining)
            continue
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            patched_files.append(rel_path.as_posix())
    return patched_files, findings


def main() -> int:
    args = parse_args()
    repo_root = args.repo_root.expanduser().resolve()

    if args.check_only:
        findings, by_file = check_repo(repo_root)
        payload = {
            "status": "ok" if not findings else "failed",
            "mode": "check-only",
            "repo_root": str(repo_root),
            "patched_files": [],
            "missing_markers_by_file": by_file,
            "findings": findings,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if not findings else 1

    patched_files, patch_findings = patch_repo(repo_root)
    check_findings, by_file = check_repo(repo_root)
    findings = patch_findings + check_findings
    payload = {
        "status": "ok" if not findings else "failed",
        "mode": "patch",
        "repo_root": str(repo_root),
        "patched_files": patched_files,
        "missing_markers_by_file": by_file,
        "findings": findings,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
