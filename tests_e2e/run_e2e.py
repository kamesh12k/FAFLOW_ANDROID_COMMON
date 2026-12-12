"""Unified tiered E2E CLI runner for FAFLOW ERP & GOVERNANCE OS."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS_E2E_DIR = Path(__file__).resolve().parent
DEFAULT_PYTHON = Path(
    r"C:\Users\kames\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
)
DEFAULT_VENV_SITE = Path(r"B:\FAFLOW_UNIFIED\backend\venv\Lib\site-packages")
DEFAULT_GO_EXE = Path(r"B:\GOVERNANCE_FAFLOW_OS\.tools\go\bin\go.exe")
DEFAULT_NODE_EXE = Path(r"B:\GOVERNANCE_FAFLOW_OS\.tools\node\node.exe")
PLAYWRIGHT_CLI = Path(
    r"B:\FAFLOW_UNIFIED\frontend\node_modules\@playwright\test\cli.js"
)

FEATURE_CHOICES = [f"f{i}" for i in range(2, 17)]


def _resolve_python() -> str:
    if DEFAULT_PYTHON.exists():
        return str(DEFAULT_PYTHON)
    return sys.executable


def _build_env(live: bool) -> dict[str, str]:
    env = os.environ.copy()
    py_parts = [str(TESTS_E2E_DIR)]
    if DEFAULT_VENV_SITE.exists():
        py_parts.insert(0, str(DEFAULT_VENV_SITE))
    if existing := env.get("PYTHONPATH"):
        py_parts.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(py_parts)

    if live:
        env["FAFLOW_E2E_LIVE"] = "1"
    return env


def _build_marker_expr(tier: str, feature: str | None) -> str | None:
    parts: list[str] = []
    if tier != "all":
        parts.append(f"tier{tier}")
    if feature:
        parts.append(feature)
    if not parts:
        return None
    return " and ".join(parts)


def run_pytest(args: argparse.Namespace, env: dict[str, str]) -> int:
    python_exe = _resolve_python()
    cmd = [
        python_exe,
        "-m",
        "pytest",
        "-c",
        str(TESTS_E2E_DIR / "pytest.ini"),
        str(TESTS_E2E_DIR),
    ]
    marker_expr = _build_marker_expr(args.tier, args.feature)
    if marker_expr:
        cmd.extend(["-m", marker_expr])
    if args.collect_only:
        cmd.append("--collect-only")

    print(f"[run_e2e] Python command: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(TESTS_E2E_DIR), env=env)
    return proc.returncode


def run_go_e2e(env: dict[str, str]) -> int:
    go_exe = str(DEFAULT_GO_EXE if DEFAULT_GO_EXE.exists() else "go")
    go_dir = TESTS_E2E_DIR / "go_e2e"
    cmd = [go_exe, "test", "-count=1", "-v", "./..."]
    print(f"[run_e2e] Go command (cwd={go_dir}): {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(go_dir), env=env)
    return proc.returncode


def run_ui_e2e(env: dict[str, str]) -> int:
    node_exe = str(DEFAULT_NODE_EXE if DEFAULT_NODE_EXE.exists() else "node")
    ui_dir = TESTS_E2E_DIR / "ui_e2e"
    ui_env = env.copy()
    node_bin_dir = str(DEFAULT_NODE_EXE.parent)
    if DEFAULT_NODE_EXE.parent.exists():
        ui_env["PATH"] = node_bin_dir + os.pathsep + ui_env.get("PATH", "")
    existing_node_path = ui_env.get("NODE_PATH", "")
    frontend_nm = r"B:\FAFLOW_UNIFIED\frontend\node_modules"
    ui_env["NODE_PATH"] = (
        f"{frontend_nm}{os.pathsep}{existing_node_path}"
        if existing_node_path
        else frontend_nm
    )

    if PLAYWRIGHT_CLI.exists():
        cmd = [
            node_exe,
            str(PLAYWRIGHT_CLI),
            "test",
            "--config",
            str(ui_dir / "playwright.config.mjs"),
        ]
    else:
        cmd = ["npx", "playwright", "test", "--config", str(ui_dir / "playwright.config.mjs")]

    with tempfile.TemporaryDirectory(prefix="faflow_pw_") as tmp_dir:
        ui_env["PLAYWRIGHT_OUTPUT_DIR"] = tmp_dir
        try:
            print(f"[run_e2e] UI command (cwd={ui_dir}): {' '.join(cmd)}")
            proc = subprocess.run(cmd, cwd=str(ui_dir), env=ui_env)
            return proc.returncode
        finally:
            shutil.rmtree(ui_dir / "test-results", ignore_errors=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run FAFLOW ERP & GOVERNANCE OS opaque-box E2E tests."
    )
    parser.add_argument(
        "--tier",
        choices=["1", "2", "3", "4", "all"],
        default="all",
        help="Test tier to execute (default: all)",
    )
    parser.add_argument(
        "--feature",
        choices=FEATURE_CHOICES,
        default=None,
        help="Filter by feature marker (f2..f16)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Enable strict live-server & live-DB mode (sets FAFLOW_E2E_LIVE=1)",
    )
    parser.add_argument(
        "--include-go",
        action="store_true",
        help="Also run standalone Go black-box E2E suite (go_e2e)",
    )
    parser.add_argument(
        "--include-ui",
        action="store_true",
        help="Also run headless Edge Playwright UI & token suite (ui_e2e)",
    )
    parser.add_argument(
        "--collect-only",
        action="store_true",
        help="Collect pytest cases without executing them",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    env = _build_env(live=args.live)

    rc = run_pytest(args, env)
    if rc != 0:
        return rc

    if args.include_go and not args.collect_only:
        rc = run_go_e2e(env)
        if rc != 0:
            return rc

    if args.include_ui and not args.collect_only:
        rc = run_ui_e2e(env)
        if rc != 0:
            return rc

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
