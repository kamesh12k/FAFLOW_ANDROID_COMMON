"""Feature #15: Unified Design System (FAFLOW DS v3) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from harness.clients import E2EConfig
from harness.crypto_helpers import wcag_contrast_ratio


def _resolve_token_value(raw: str, tokens: dict[str, Any]) -> str:
    if not isinstance(raw, str):
        return str(raw)
    m = re.fullmatch(r"\{([^}]+)\}", raw.strip())
    if not m:
        return raw
    cur: Any = tokens
    for part in m.group(1).split("."):
        cur = cur[part]
    return _resolve_token_value(cur, tokens)


def _parse_css_custom_props(css_block: str) -> dict[str, str]:
    return {
        name.strip(): val.strip()
        for name, val in re.findall(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;]+);", css_block)
    }


def _extract_console_themes(tokens_css: str) -> dict[str, dict[str, str]]:
    themes: dict[str, dict[str, str]] = {}
    dark_match = re.search(
        r':root,\s*\[data-theme="dark"\]\s*\{(.*?)\}',
        tokens_css,
        flags=re.DOTALL,
    )
    if dark_match:
        themes["dark"] = _parse_css_custom_props(dark_match.group(1))

    for theme_name in ("light", "contrast"):
        m = re.search(
            rf'\[data-theme="{theme_name}"\]\s*\{{(.*?)\}}',
            tokens_css,
            flags=re.DOTALL,
        )
        if m:
            themes[theme_name] = _parse_css_custom_props(m.group(1))

    univ_match = re.search(
        r"/\* Universal Typography & Metrics \*/\s*:root\s*\{(.*?)\}",
        tokens_css,
        flags=re.DOTALL,
    )
    if univ_match:
        themes["universal"] = _parse_css_custom_props(univ_match.group(1))
    return themes


def _parse_rem_or_px_to_px(val: str) -> float:
    v = val.strip().lower()
    if v.endswith("px"):
        return float(v[:-2])
    if v.endswith("rem"):
        return float(v[:-3]) * 16.0
    raise ValueError(f"Unsupported CSS dimension unit: {val!r}")


def _load_design_artifacts(cfg: E2EConfig) -> dict[str, Any]:
    tokens_json = json.loads(
        (cfg.repo_root / "design" / "tokens" / "faflow_design_tokens.json").read_text(
            encoding="utf-8"
        )
    )
    design_css = (
        cfg.repo_root / "frontend" / "src" / "tokens" / "designTokens.css"
    ).read_text(encoding="utf-8")
    tailwind_js = (
        cfg.repo_root / "frontend" / "src" / "tokens" / "tailwindTheme.js"
    ).read_text(encoding="utf-8")
    color_kt = (
        cfg.repo_root
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "governence"
        / "faflow"
        / "ui"
        / "theme"
        / "Color.kt"
    ).read_text(encoding="utf-8")
    tokens_kt = (
        cfg.repo_root
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "governence"
        / "faflow"
        / "ui"
        / "theme"
        / "FaflowDesignTokens.kt"
    ).read_text(encoding="utf-8")
    console_css = (cfg.os_root / "console" / "src" / "styles" / "tokens.css").read_text(
        encoding="utf-8"
    )
    return {
        "tokens_json": tokens_json,
        "design_css": design_css,
        "design_css_props": _parse_css_custom_props(design_css),
        "tailwind_js": tailwind_js,
        "color_kt": color_kt,
        "tokens_kt": tokens_kt,
        "console_css": console_css,
        "console_themes": _extract_console_themes(console_css),
    }


def _validate_token_parity(
    tokens_json: dict[str, Any],
    design_css_props: dict[str, str],
    tailwind_js: str,
    color_kt: str,
) -> list[str]:
    drifts: list[str] = []
    prim_colors = tokens_json["primitive"]["color"]
    for family, shades in prim_colors.items():
        for shade, hex_val in shades.items():
            css_key = f"--faflow-{family}-{shade}"
            css_val = design_css_props.get(css_key)
            if css_val is None or css_val.upper() != hex_val.upper():
                drifts.append(f"CSS drift {css_key}: json={hex_val} css={css_val}")

    brand = tokens_json["semantic"]["color"]["brand"]
    expected_brand_css = {
        "--color-primary": _resolve_token_value(brand["primary"], tokens_json),
        "--color-secondary": _resolve_token_value(brand["secondary"], tokens_json),
        "--color-tertiary": _resolve_token_value(brand["tertiary"], tokens_json),
        "--color-accent": _resolve_token_value(brand["accent"], tokens_json),
    }
    for css_var, expected_hex in expected_brand_css.items():
        actual_hex = design_css_props.get(css_var)
        if not actual_hex or actual_hex.upper() != expected_hex.upper():
            drifts.append(f"Brand CSS drift {css_var}: json={expected_hex} css={actual_hex}")
        if expected_hex.upper() not in tailwind_js.upper():
            drifts.append(f"Tailwind drift: missing {expected_hex} for {css_var}")
        kt_hex = "0XFF" + expected_hex.lstrip("#").upper()
        if kt_hex not in color_kt.upper():
            drifts.append(f"Android Color.kt drift: missing 0xFF{expected_hex.lstrip('#').upper()} for {css_var}")
    return drifts


def _resolve_role_tokens(role_name: str, tokens_json: dict[str, Any]) -> dict[str, str]:
    roles = tokens_json["semantic"]["color"]["roles"]
    key = (role_name or "").strip().lower()
    if key in roles:
        return roles[key]
    neutral = tokens_json["semantic"]["color"]["status"]["neutral"]
    return {
        "primary": neutral["text"],
        "bg": neutral["bg"],
        "border": neutral["border"],
    }


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f15
def test_t1_f15_01_token_parity_across_json_css_tailwind_and_android(
    e2e_config: E2EConfig,
) -> None:
    artifacts = _load_design_artifacts(e2e_config)
    drifts = _validate_token_parity(
        artifacts["tokens_json"],
        artifacts["design_css_props"],
        artifacts["tailwind_js"],
        artifacts["color_kt"],
    )
    assert not drifts, "Token parity mismatch:\n" + "\n".join(drifts)

    # Verify spacing tokens match FaflowDesignTokens.kt
    spacing = artifacts["tokens_json"]["primitive"]["spacing"]
    for name, px_str in spacing.items():
        dp_val = px_str.replace("px", ".dp")
        assert f"val {name}: Dp = {dp_val}" in artifacts["tokens_kt"]


@pytest.mark.tier1
@pytest.mark.f15
def test_t1_f15_02_semantic_text_and_status_wcag_aa_contrast(
    e2e_config: E2EConfig,
) -> None:
    tokens = _load_design_artifacts(e2e_config)["tokens_json"]
    sem = tokens["semantic"]["color"]
    card_bg = _resolve_token_value(sem["surface"]["card"], tokens)
    canvas_bg = _resolve_token_value(sem["surface"]["background"], tokens)

    for text_key in ("primary", "secondary", "muted", "brand"):
        fg = _resolve_token_value(sem["text"][text_key], tokens)
        assert wcag_contrast_ratio(fg, card_bg) >= 4.5, (
            f"text.{text_key} ({fg}) on card ({card_bg}) failed WCAG AA"
        )
        assert wcag_contrast_ratio(fg, canvas_bg) >= 4.5, (
            f"text.{text_key} ({fg}) on background ({canvas_bg}) failed WCAG AA"
        )

    for status_name, pair in sem["status"].items():
        ratio = wcag_contrast_ratio(pair["text"], pair["bg"])
        assert ratio >= 4.5, (
            f"status.{status_name} ({pair['text']} on {pair['bg']}) = {ratio:.2f} < 4.5"
        )


@pytest.mark.tier1
@pytest.mark.f15
def test_t1_f15_03_console_high_contrast_theme_wcag_aaa(
    e2e_config: E2EConfig,
) -> None:
    themes = _load_design_artifacts(e2e_config)["console_themes"]
    assert {"dark", "light", "contrast"}.issubset(themes.keys())

    # Light & dark themes must satisfy WCAG AA (>= 4.5:1)
    for theme_name in ("light", "dark"):
        t = themes[theme_name]
        for txt_var in ("--text-primary", "--text-secondary"):
            for bg_var in ("--bg-canvas", "--bg-surface"):
                ratio = wcag_contrast_ratio(t[txt_var], t[bg_var])
                assert ratio >= 4.5, f"{theme_name} {txt_var}/{bg_var} = {ratio:.2f} < 4.5"

    # High-contrast theme must satisfy WCAG AAA (>= 7.0:1)
    hc = themes["contrast"]
    assert hc["--bg-canvas"].lower() == "#000000"
    assert hc["--text-primary"].lower() == "#ffffff"
    assert hc["--focus-ring"].lower() == "#facc15"

    for txt_var in ("--text-primary", "--text-secondary", "--text-muted", "--color-brand", "--focus-ring"):
        for bg_var in ("--bg-canvas", "--bg-surface"):
            ratio = wcag_contrast_ratio(hc[txt_var], hc[bg_var])
            assert ratio >= 7.0, f"contrast {txt_var}/{bg_var} = {ratio:.2f} < 7.0 (AAA)"


@pytest.mark.tier1
@pytest.mark.f15
def test_t1_f15_04_interaction_touch_targets_and_focus_ring_contract(
    e2e_config: E2EConfig,
) -> None:
    artifacts = _load_design_artifacts(e2e_config)
    interaction = artifacts["tokens_json"]["semantic"]["interaction"]
    assert _parse_rem_or_px_to_px(interaction["minTouchTarget"]) >= 48.0
    assert _parse_rem_or_px_to_px(interaction["focusRingWidth"]) >= 2.0

    assert "val minTouchTarget: Dp = 48.dp" in artifacts["tokens_kt"]
    assert artifacts["design_css_props"].get("--color-border-focus") == "#1B3A6B"
    for theme_name in ("dark", "light", "contrast"):
        assert "--focus-ring" in artifacts["console_themes"][theme_name]
        assert "--focus-ring-offset" in artifacts["console_themes"][theme_name]


@pytest.mark.tier1
@pytest.mark.f15
def test_t1_f15_05_role_token_mapping_and_android_parity(
    e2e_config: E2EConfig,
) -> None:
    artifacts = _load_design_artifacts(e2e_config)
    tokens = artifacts["tokens_json"]
    roles = tokens["semantic"]["color"]["roles"]
    assert {"teacher", "hod", "principal", "governance", "manager", "staff"}.issubset(
        roles.keys()
    )

    for role_name, role_spec in roles.items():
        ratio = wcag_contrast_ratio(role_spec["primary"], role_spec["bg"])
        assert ratio >= 4.5, f"Role {role_name} contrast {ratio:.2f} < 4.5"
        kt_primary = "0XFF" + role_spec["primary"].lstrip("#").upper()
        kt_bg = "0XFF" + role_spec["bg"].lstrip("#").upper()
        assert kt_primary in artifacts["tokens_kt"].upper()
        assert kt_bg in artifacts["tokens_kt"].upper()


# ---------------------------------------------------------------------------
# Tier 2: Boundary, Regression & Negative Cases (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f15
def test_t2_f15_01_contrast_regression_gate_rejects_low_contrast(
    e2e_config: E2EConfig,
) -> None:
    tokens = _load_design_artifacts(e2e_config)["tokens_json"]
    card_bg = tokens["semantic"]["color"]["surface"]["card"]
    disabled_fg = tokens["semantic"]["color"]["disabled"]["text"]
    # Disabled/placeholder text (#94A3B8 on #FFFFFF) is < 4.5:1; must never pass active AA gate
    assert wcag_contrast_ratio(disabled_fg, card_bg) < 4.5
    assert wcag_contrast_ratio("#FACC15", "#FFFFFF") < 4.5


@pytest.mark.tier2
@pytest.mark.f15
def test_t2_f15_02_unknown_role_fallback_resolves_to_neutral_status(
    e2e_config: E2EConfig,
) -> None:
    tokens = _load_design_artifacts(e2e_config)["tokens_json"]
    for unknown_role in ("", "CUSTOM_EXTERNAL_AUDITOR", "   "):
        resolved = _resolve_role_tokens(unknown_role, tokens)
        neutral = tokens["semantic"]["color"]["status"]["neutral"]
        assert resolved["primary"] == neutral["text"]
        assert resolved["bg"] == neutral["bg"]
        assert wcag_contrast_ratio(resolved["primary"], resolved["bg"]) >= 4.5


def _audit_touch_target_artifacts(
    cfg: E2EConfig,
    *,
    tokens_json: dict[str, Any] | None = None,
    tokens_kt_text: str | None = None,
    main_bottom_nav_kt_text: str | None = None,
    bottom_nav_jsx_text: str | None = None,
    ui_spec_mjs_text: str | None = None,
) -> list[str]:
    """Audit real DS v3 token, Android Compose, Web BottomNav, and Playwright UI touch-target rules."""
    violations: list[str] = []

    if tokens_json is None:
        tokens_json = json.loads(
            (cfg.repo_root / "design" / "tokens" / "faflow_design_tokens.json").read_text(
                encoding="utf-8"
            )
        )
    if tokens_kt_text is None:
        tokens_kt_text = (
            cfg.repo_root
            / "android"
            / "app"
            / "src"
            / "main"
            / "java"
            / "com"
            / "governence"
            / "faflow"
            / "ui"
            / "theme"
            / "FaflowDesignTokens.kt"
        ).read_text(encoding="utf-8")
    if main_bottom_nav_kt_text is None:
        main_bottom_nav_kt_text = (
            cfg.repo_root
            / "android"
            / "app"
            / "src"
            / "main"
            / "java"
            / "com"
            / "governence"
            / "faflow"
            / "ui"
            / "components"
            / "MainBottomNavigation.kt"
        ).read_text(encoding="utf-8")
    if bottom_nav_jsx_text is None:
        bottom_nav_jsx_text = (
            cfg.repo_root / "frontend" / "src" / "components" / "layout" / "BottomNav.jsx"
        ).read_text(encoding="utf-8")
    if ui_spec_mjs_text is None:
        ui_spec_mjs_text = (
            cfg.repo_root / "tests_e2e" / "ui_e2e" / "design_tokens_ui.spec.mjs"
        ).read_text(encoding="utf-8")

    # 1. DS v3 JSON tokens: semantic.interaction.minTouchTarget and primitive.spacing.giant
    min_touch_raw = tokens_json["semantic"]["interaction"]["minTouchTarget"]
    if _parse_rem_or_px_to_px(min_touch_raw) < 48.0:
        violations.append(f"semantic.interaction.minTouchTarget={min_touch_raw} < 48px")

    giant_raw = tokens_json["primitive"]["spacing"]["giant"]
    if _parse_rem_or_px_to_px(giant_raw) < 48.0:
        violations.append(f"primitive.spacing.giant={giant_raw} < 48px")

    # 2. Android FaflowDesignTokens.kt: minTouchTarget Dp
    kt_match = re.search(
        r"val\s+minTouchTarget\s*:\s*Dp\s*=\s*(\d+(?:\.\d+)?)\.dp",
        tokens_kt_text,
    )
    if not kt_match:
        violations.append("FaflowDesignTokens.kt missing val minTouchTarget: Dp")
    elif float(kt_match.group(1)) < 48.0:
        violations.append(f"FaflowDesignTokens.kt minTouchTarget={kt_match.group(1)}.dp < 48.dp")

    # 3. Android MainBottomNavigation.kt: defaultMinSize(minHeight = ...)
    nav_kt_matches = re.findall(
        r"defaultMinSize\(\s*minHeight\s*=\s*(\d+(?:\.\d+)?)\.dp\s*\)",
        main_bottom_nav_kt_text,
    )
    if not nav_kt_matches:
        violations.append("MainBottomNavigation.kt missing defaultMinSize(minHeight=...dp)")
    for dp_str in nav_kt_matches:
        if float(dp_str) < 48.0:
            violations.append(f"MainBottomNavigation.kt minHeight={dp_str}.dp < 48.dp")

    # 4. Web BottomNav.jsx: all min-h-[...px] touch targets
    jsx_matches = re.findall(r"min-h-\[(\d+(?:\.\d+)?)px\]", bottom_nav_jsx_text)
    if not jsx_matches:
        violations.append("BottomNav.jsx missing min-h-[...px] touch target constraints")
    for px_str in jsx_matches:
        if float(px_str) < 48.0:
            violations.append(f"BottomNav.jsx min-h-[{px_str}px] < 48px")

    # 5. Playwright UI spec confirms >= 48px checks on Web & Console buttons
    for metric_name in ("btnWidth", "btnHeight", "consoleBtnWidth", "consoleBtnHeight"):
        pat = rf"expect\(metrics\.webResults\.{metric_name}\)\.toBeGreaterThanOrEqual\((\d+)\)"
        m = re.search(pat, ui_spec_mjs_text)
        if not m:
            violations.append(f"design_tokens_ui.spec.mjs missing {metric_name} >= 48 assertion")
        elif int(m.group(1)) < 48:
            violations.append(
                f"design_tokens_ui.spec.mjs {metric_name} floor={m.group(1)} < 48"
            )

    return violations


@pytest.mark.tier2
@pytest.mark.f15
def test_t2_f15_03_undersized_touch_target_rejected_by_audit_rule(
    e2e_config: E2EConfig,
) -> None:
    # 1. Real unmodified repository DS v3 & UI touch-target artifacts must pass with 0 violations
    baseline_violations = _audit_touch_target_artifacts(e2e_config)
    assert not baseline_violations, (
        "Touch-target audit failed on unmodified repo artifacts:\n"
        + "\n".join(baseline_violations)
    )

    artifacts = _load_design_artifacts(e2e_config)
    tokens_json = artifacts["tokens_json"]
    tokens_kt_text = artifacts["tokens_kt"]
    bottom_nav_jsx_text = (
        e2e_config.repo_root / "frontend" / "src" / "components" / "layout" / "BottomNav.jsx"
    ).read_text(encoding="utf-8")
    ui_index_jsx_text = (
        e2e_config.repo_root / "frontend" / "src" / "components" / "ui" / "index.jsx"
    ).read_text(encoding="utf-8")

    # 2. Substituting real undersized spacing tokens from faflow_design_tokens.json ("huge", "xxxl")
    #    and compact button heights from frontend/src/components/ui/index.jsx must be rejected
    undersized_candidates = [
        tokens_json["primitive"]["spacing"]["huge"],
        tokens_json["primitive"]["spacing"]["xxxl"],
    ]
    ui_btn_heights = [
        f"{px}px"
        for px in re.findall(r"min-h-\[(\d+(?:\.\d+)?)px\]", ui_index_jsx_text)
        if float(px) < 48.0
    ]
    assert ui_btn_heights, "Expected compact button sizes (<48px) in frontend/src/components/ui/index.jsx"
    for candidate in undersized_candidates + ui_btn_heights:
        mutated_json = copy.deepcopy(tokens_json)
        mutated_json["semantic"]["interaction"]["minTouchTarget"] = candidate
        errs = _audit_touch_target_artifacts(e2e_config, tokens_json=mutated_json)
        assert errs, f"Audit rule failed to reject undersized minTouchTarget={candidate}"

    # 3. Undersized Android FaflowDesignTokens.kt (44.dp) and Web BottomNav.jsx (min-h-[44px]) must be flagged
    mutated_kt = re.sub(
        r"val\s+minTouchTarget\s*:\s*Dp\s*=\s*\d+(?:\.\d+)?\.dp",
        "val minTouchTarget: Dp = 44.dp",
        tokens_kt_text,
    )
    kt_errs = _audit_touch_target_artifacts(e2e_config, tokens_kt_text=mutated_kt)
    assert any("FaflowDesignTokens.kt" in e and "44.dp" in e for e in kt_errs), kt_errs

    mutated_jsx = bottom_nav_jsx_text.replace("min-h-[48px]", "min-h-[44px]")
    jsx_errs = _audit_touch_target_artifacts(e2e_config, bottom_nav_jsx_text=mutated_jsx)
    assert any("BottomNav.jsx" in e and "44px" in e for e in jsx_errs), jsx_errs


@pytest.mark.tier2
@pytest.mark.f15
def test_t2_f15_04_token_drift_detection_catches_mutated_json_hex(
    e2e_config: E2EConfig,
) -> None:
    artifacts = _load_design_artifacts(e2e_config)
    mutated = copy.deepcopy(artifacts["tokens_json"])
    mutated["primitive"]["color"]["navy"]["600"] = "#123456"

    drifts = _validate_token_parity(
        mutated,
        artifacts["design_css_props"],
        artifacts["tailwind_js"],
        artifacts["color_kt"],
    )
    assert drifts, "Expected token drift validator to reject mutated JSON hex"
    assert any("navy-600" in d or "#123456" in d for d in drifts)


@pytest.mark.tier2
@pytest.mark.f15
def test_t2_f15_05_font_size_floor_and_focus_ring_completeness(
    e2e_config: E2EConfig,
) -> None:
    artifacts = _load_design_artifacts(e2e_config)
    univ = artifacts["console_themes"]["universal"]
    base_px = _parse_rem_or_px_to_px(univ["--font-size-base"])
    assert base_px >= 14.0, f"Console base font size {base_px}px < 14px floor"

    web_base_px = _parse_rem_or_px_to_px(
        artifacts["tokens_json"]["primitive"]["typography"]["fontSize"]["base"]
    )
    assert web_base_px >= 14.0

    # Negative check: font size 12px violates the 14px GUI floor
    assert _parse_rem_or_px_to_px("0.75rem") < 14.0
