"""Совместимость навыков с зафиксированной тройкой simintech-code и MCP."""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "skills-catalog"


def _checkout(env_name: str, sibling: str) -> Path:
    raw = os.environ.get(env_name)
    if raw:
        path = Path(raw)
        if not path.is_dir():
            pytest.fail(f"{env_name}={raw!r} не каталог")
        return path
    path = REPO.parent / sibling
    if path.is_dir():
        return path
    pytest.skip(f"нет checkout {sibling}; задайте {env_name}")


def _compat() -> dict:
    return yaml.safe_load((REPO / "compat.yaml").read_text(encoding="utf-8"))


def _skill_text(skill: str) -> str:
    return (CATALOG / skill / "SKILL.md").read_text(encoding="utf-8")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _route_manifest(mcp_dir: Path):
    path = mcp_dir / "simintech_mcp" / "route_manifest.py"
    if not path.is_file():
        pytest.fail(f"в checkout MCP нет {path}")
    spec = importlib.util.spec_from_file_location(
        "_skill_compat_route_manifest", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _tool_signatures(mcp_dir: Path) -> dict[str, set[str]]:
    signatures: dict[str, set[str]] = {}
    for path in sorted((mcp_dir / "simintech_mcp" / "tools").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            names = {
                arg.arg for arg in (
                    list(node.args.posonlyargs) + list(node.args.args)
                    + list(node.args.kwonlyargs))
                if arg.arg not in ("self", "cls")
            }
            signatures[node.name] = names
    return signatures


def _mcp_resources(mcp_dir: Path) -> set[str]:
    found: set[str] = set()
    for name in ("resources.py", "tool_docs.py"):
        path = mcp_dir / "simintech_mcp" / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        found.update(re.findall(
            r'@mcp\.resource\("(simintech://[^"]+)"\)', text))
    return found


def test_compat_revisions_are_fixed_and_present_in_ci():
    compat = _compat()
    assert compat["format"] == "simintech-skill-compat/1"
    revisions = compat["revisions"]
    code_sha = revisions["simintech_code"]
    mcp_sha = revisions["simintech_mcp"]
    assert re.fullmatch(r"[0-9a-f]{40}", code_sha)
    assert re.fullmatch(r"[0-9a-f]{40}", mcp_sha)
    workflow = (REPO / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8")
    assert f"ref: {code_sha}" in workflow
    assert f"ref: {mcp_sha}" in workflow
    assert "SIMINTECH_CODE_DIR" in workflow
    assert "SIMINTECH_MCP_DIR" in workflow


def test_checkouts_match_compat_revisions():
    if shutil.which("git") is None:
        pytest.skip("git недоступен")
    compat = _compat()["revisions"]
    code_dir = _checkout("SIMINTECH_CODE_DIR", "simintech-code")
    mcp_dir = _checkout("SIMINTECH_MCP_DIR", "simintech-mcp")
    for path, expected, label in (
            (code_dir, compat["simintech_code"], "simintech-code"),
            (mcp_dir, compat["simintech_mcp"], "simintech-mcp")):
        result = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=False)
        if result.returncode != 0:
            pytest.skip(f"{label}: checkout без git-метаданных")
        assert result.stdout.strip() == expected, label


def test_mcp_resources_and_scenarios_match_pinned_revision():
    compat = _compat()
    mcp_dir = _checkout("SIMINTECH_MCP_DIR", "simintech-mcp")
    rm = _route_manifest(mcp_dir)
    signatures = _tool_signatures(mcp_dir)
    resources = _mcp_resources(mcp_dir)
    for uri in compat["required_resources"]:
        assert uri in resources, uri
    for scenario in compat["scenarios"]:
        tool = scenario["tool"]
        assert tool in rm.tool_names(), tool
        route = rm.get_tool_route(tool)
        variants = {variant.id: variant for variant in route.variants}
        assert scenario["variant"] in variants, scenario["id"]
        variant = variants[scenario["variant"]]
        assert variant.status == scenario["status"], scenario["id"]
        assert tool in signatures, f"нет сигнатуры {tool}"
        missing = set(scenario["args"]) - signatures[tool]
        assert not missing, f"{tool}: нет аргументов {sorted(missing)}"

        required = set(scenario["required_tools"])
        optional = set(scenario["optional_tools"])
        assert not (required & optional), scenario["id"]
        assert (required | optional) <= set(rm.tool_names()), scenario["id"]
        manifest = yaml.safe_load(
            (CATALOG / scenario["skill"] / "manifest.yaml").read_text(
                encoding="utf-8"))
        manifest_tools = set(
            (manifest.get("requires") or {}).get("mcp_tools") or [])
        assert required <= manifest_tools, (
            f"{scenario['id']}: манифест {scenario['skill']} не содержит "
            f"{sorted(required - manifest_tools)}")

        text = _flat(_skill_text(scenario["skill"]))
        expected = scenario["expected"]
        if expected == "allowed":
            assert variant.status == "verified"
            assert variant.backend in ("file_only", "passive")
        elif expected == "route_unverified_by_mode":
            assert scenario["mode"] == "auto"
            assert variant.status != "verified" or variant.backend == "com_live"
            assert "route_unverified_by_mode" in text
        elif expected == "unverified_tool_error_without_time_marker":
            assert scenario["mode"] == "cli"
            assert variant.status != "verified"
            for needle in ("end_time", "итоговый маркер", "возвращает ошибку",
                           "unverified"):
                assert needle in text, (scenario["id"], needle)
        elif expected == "com_forbidden_by_mode_in_strict_modes":
            assert variant.backend == "com_live"
            for needle in (
                    "SIMINTECH_MCP_BACKEND=auto|cli|file|com",
                    "route_unverified_by_mode", "unverified"):
                assert needle in text, (scenario["id"], needle)
        else:
            pytest.fail(f"неизвестное ожидание сценария: {expected}")

        artifact = scenario["artifact"]
        if artifact != "none":
            for needle in ("SIMINTECH_OUTPUT_DIR", "Файлы артефактов"):
                if needle in artifact:
                    assert needle in text, (scenario["id"], needle)
