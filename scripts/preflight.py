from __future__ import annotations

import asyncio
import importlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TIMEOUT_SECONDS = 5.0

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str = ""


def env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def timeout_seconds() -> float:
    raw = os.getenv("PREFLIGHT_TIMEOUT_SECONDS")
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        return float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def run_command(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def pass_check(name: str, detail: str = "") -> CheckResult:
    return CheckResult(name=name, ok=True, detail=detail)


def fail_check(name: str, detail: str) -> CheckResult:
    return CheckResult(name=name, ok=False, detail=detail)


def check_project_files() -> CheckResult:
    required_paths = [
        "pyproject.toml",
        "uv.lock",
        ".venv",
        "atguigu",
        "flow_config/user_flows.yml",
        "flow_config/system_flows.yml",
    ]
    missing = [path for path in required_paths if not (PROJECT_ROOT / path).exists()]
    if missing:
        return fail_check("project files", f"missing: {', '.join(missing)}")
    return pass_check("project files", "required files exist")


def check_python_env() -> CheckResult:
    executable = Path(sys.executable)
    prefix = Path(sys.prefix).resolve()
    venv_dir = (PROJECT_ROOT / ".venv").resolve()
    if prefix != venv_dir:
        return fail_check("python env", f"not using project .venv: executable={executable}, prefix={prefix}")
    version = ".".join(str(part) for part in sys.version_info[:3])
    return pass_check("python env", f"{version} at {executable}, prefix={prefix}")


def check_uv_lock() -> CheckResult:
    result = run_command(["uv", "lock", "--check"])
    if result.returncode != 0:
        return fail_check("uv lock", (result.stderr or result.stdout).strip())
    return pass_check("uv lock", "pyproject.toml and uv.lock are consistent")


def check_uv_sync() -> CheckResult:
    result = run_command(["uv", "sync", "--frozen", "--check"])
    if result.returncode != 0:
        return fail_check("uv sync", (result.stderr or result.stdout).strip())
    return pass_check("uv sync", "project environment is synchronized")


def check_uv_pip() -> CheckResult:
    result = run_command(["uv", "pip", "check"])
    if result.returncode != 0:
        return fail_check("uv pip check", (result.stderr or result.stdout).strip())
    return pass_check("uv pip check", "installed packages are compatible")


def check_imports() -> CheckResult:
    modules = [
        "fastapi",
        "httpx",
        "sqlalchemy",
        "aiomysql",
        "yaml",
        "jinja2",
        "pydantic_settings",
        "langchain",
        "langchain_openai",
        "cryptography",
    ]
    failed: list[str] = []
    for module in modules:
        try:
            importlib.import_module(module)
        except Exception as exc:
            failed.append(f"{module}: {exc}")
    if failed:
        return fail_check("imports", "; ".join(failed))
    return pass_check("imports", f"{len(modules)} modules imported")


def check_settings() -> CheckResult:
    try:
        from atguigu.conf.config import settings
    except Exception as exc:
        return fail_check("settings", f"failed to load settings: {exc}")

    safe_detail = (
        f"env={settings.app_env}, "
        f"model={settings.llm_model}, "
        f"commerce_api_base_url={settings.commerce_api_base_url}, "
        f"database_url_set={bool(settings.database_url)}"
    )
    return pass_check("settings", safe_detail)


def validate_next_refs(flow_id: str, step_ids: set[str], next_value: Any) -> list[str]:
    errors: list[str] = []
    if next_value in (None, []):
        return errors
    if isinstance(next_value, str):
        if next_value not in step_ids:
            errors.append(f"{flow_id}: next points to unknown step '{next_value}'")
        return errors
    if isinstance(next_value, list):
        for item in next_value:
            if isinstance(item, dict):
                target = item.get("then") or item.get("else")
                if target and target not in step_ids:
                    errors.append(f"{flow_id}: conditional next points to unknown step '{target}'")
            else:
                errors.append(f"{flow_id}: unsupported next item {item!r}")
        return errors
    errors.append(f"{flow_id}: unsupported next value {next_value!r}")
    return errors


def check_flow_yaml() -> CheckResult:
    errors: list[str] = []
    all_flow_ids: set[str] = set()
    slot_names: set[str] = set()

    for relative_path in ["flow_config/user_flows.yml", "flow_config/system_flows.yml"]:
        path = PROJECT_ROOT / relative_path
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{relative_path}: yaml parse failed: {exc}")
            continue

        if not isinstance(data, dict):
            errors.append(f"{relative_path}: root must be a mapping")
            continue

        slots = data.get("slots", {})
        if slots:
            if not isinstance(slots, dict):
                errors.append(f"{relative_path}: slots must be a mapping")
            else:
                slot_names.update(slots.keys())

        flows = data.get("flows")
        if not isinstance(flows, dict) or not flows:
            errors.append(f"{relative_path}: flows must be a non-empty mapping")
            continue

        duplicate_flow_ids = all_flow_ids.intersection(flows.keys())
        if duplicate_flow_ids:
            errors.append(f"{relative_path}: duplicate flow ids: {sorted(duplicate_flow_ids)}")
        all_flow_ids.update(flows.keys())

        for flow_id, flow in flows.items():
            if not isinstance(flow, dict):
                errors.append(f"{flow_id}: flow must be a mapping")
                continue

            steps = flow.get("steps")
            if not isinstance(steps, list) or not steps:
                errors.append(f"{flow_id}: steps must be a non-empty list")
                continue

            step_ids = [step.get("id") for step in steps if isinstance(step, dict)]
            duplicate_step_ids = {step_id for step_id in step_ids if step_ids.count(step_id) > 1}
            if duplicate_step_ids:
                errors.append(f"{flow_id}: duplicate step ids: {sorted(duplicate_step_ids)}")

            step_id_set = {step_id for step_id in step_ids if isinstance(step_id, str)}
            if "start" not in step_id_set:
                errors.append(f"{flow_id}: missing start step")
            if "end" not in step_id_set:
                errors.append(f"{flow_id}: missing end step")

            for step in steps:
                if not isinstance(step, dict):
                    errors.append(f"{flow_id}: step must be a mapping")
                    continue

                step_id = step.get("id")
                step_type = step.get("type")
                if step_type not in {"start", "collect", "action", "end"}:
                    errors.append(f"{flow_id}.{step_id}: unsupported type {step_type!r}")
                if step_type == "collect":
                    slot_name = step.get("slot_name")
                    if not slot_name:
                        errors.append(f"{flow_id}.{step_id}: collect step missing slot_name")
                    elif slot_names and slot_name not in slot_names:
                        errors.append(f"{flow_id}.{step_id}: unknown slot '{slot_name}'")
                if step_type == "action" and not step.get("action"):
                    errors.append(f"{flow_id}.{step_id}: action step missing action")

                errors.extend(validate_next_refs(flow_id, step_id_set, step.get("next")))

    if errors:
        return fail_check("flow yaml", "\n".join(errors))
    return pass_check("flow yaml", f"{len(all_flow_ids)} flows validated")


async def check_commerce_api() -> CheckResult:
    if not env_flag("CHECK_COMMERCE", True):
        return pass_check("commerce api", "skipped by CHECK_COMMERCE=0")

    try:
        from atguigu.conf.config import settings
    except Exception as exc:
        return fail_check("commerce api", f"settings unavailable: {exc}")

    url = f"{settings.commerce_api_base_url.rstrip('/')}/health"
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds(), trust_env=False) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        return fail_check("commerce api", f"{url} failed: {exc}")

    if data.get("code") != 0:
        return fail_check("commerce api", f"{url} returned unexpected payload: {data}")
    return pass_check("commerce api", f"{url} ok")


async def check_llm() -> CheckResult:
    if not env_flag("CHECK_LLM", False):
        return pass_check("llm", "skipped by default; set CHECK_LLM=1 to enable")

    try:
        from atguigu.infrastructure.llm import llm

        result = await llm.ainvoke("只回复 ok")
    except Exception as exc:
        return fail_check("llm", f"invoke failed: {exc}")

    content = getattr(result, "content", "")
    return pass_check("llm", f"invoke ok, response={content!r}")


def print_result(result: CheckResult) -> None:
    marker = "PASS" if result.ok else "FAIL"
    print(f"[{marker}] {result.name}")
    if result.detail:
        for line in result.detail.splitlines():
            print(f"       {line}")


async def main() -> int:
    checks: list[CheckResult] = [
        check_project_files(),
        check_python_env(),
        check_uv_lock(),
        check_uv_sync(),
        check_uv_pip(),
        check_imports(),
        check_settings(),
        check_flow_yaml(),
        await check_commerce_api(),
        await check_llm(),
    ]

    print(f"project: {PROJECT_ROOT}")
    for result in checks:
        print_result(result)

    failed = [result for result in checks if not result.ok]
    if failed:
        print(f"\npreflight failed: {len(failed)} check(s) failed")
        return 1

    print("\npreflight ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
