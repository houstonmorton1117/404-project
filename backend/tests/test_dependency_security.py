# backend/tests/test_dependency_security.py
# Tests for the dependency vulnerability fixes and the Content-Security-Policy font fix
# (Danovan Golding, Iteration 4).
#
# What is tested:
#   - requirements.txt pins the patched versions from the pip-audit scan (DEPENDENCY_AUDIT.md):
#     Werkzeug 3.1.9 or newer (PYSEC-2026-4312) and pytest 9.0.3 or newer (PYSEC-2026-1845),
#     and the versions actually installed are patched too.
#   - Every package in requirements.txt is pinned to an exact version (Pillow was unpinned until
#     the final iteration), so pip-audit results match what actually gets installed.
#   - The site's security headers still let Stripe work (card field, 3-D Secure pop-up, API calls).
#   - The security headers allow the Google Fonts that theme.css loads, so pages don't fall back
#     to default fonts.

import os
import re
import sys
from importlib.metadata import version as installed_version

import pytest
from packaging.version import Version

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for path in (PROJECT_ROOT, BACKEND_ROOT):
    if path not in sys.path:
        sys.path.append(path)

# Lowest versions with the fixes found by the pip-audit scan
PATCHED = {"werkzeug": "3.1.9", "pytest": "9.0.3"}


def pinned_versions():
    """{package name (lowercase): pinned version} from requirements.txt."""
    pins = {}
    with open(os.path.join(PROJECT_ROOT, "requirements.txt"), encoding="utf-8") as f:
        for line in f:
            match = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*==\s*([^\s#]+)", line)
            if match:
                pins[match.group(1).lower()] = match.group(2)
    return pins


# ---------------------------------------------------------------- dependency scan fixes

@pytest.mark.parametrize("package", sorted(PATCHED))
def test_requirements_pin_a_patched_version(package):
    pins = pinned_versions()
    assert package in pins, f"{package} is not pinned in requirements.txt"
    assert Version(pins[package]) >= Version(PATCHED[package]), (
        f"{package} {pins[package]} has a known vulnerability; use {PATCHED[package]} or newer")


@pytest.mark.parametrize("package", sorted(PATCHED))
def test_installed_version_is_patched(package):
    # Catches a venv that wasn't reinstalled after requirements.txt changed.
    assert Version(installed_version(package)) >= Version(PATCHED[package]), (
        f"run: pip install -r requirements.txt  (installed {package} {installed_version(package)})")


def test_every_requirement_is_pinned_to_an_exact_version():
    # An unpinned package (like "Pillow" on its own) installs whatever is newest, so the
    # pip-audit scan in DEPENDENCY_AUDIT.md would no longer describe what is deployed.
    unpinned = []
    with open(os.path.join(PROJECT_ROOT, "requirements.txt"), encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line and not re.match(r"^[A-Za-z0-9_.\[\]-]+\s*==\s*\S+$", line):
                unpinned.append(line)
    assert not unpinned, f"pin these to an exact version (name==x.y.z): {unpinned}"


# ---------------------------------------------------------------- security headers

@pytest.fixture
def csp():
    """The Content-Security-Policy header as {directive: set of sources}."""
    from app import create_app
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    header = app.test_client().get("/storefronts").headers.get("Content-Security-Policy", "")
    assert header, "no Content-Security-Policy header"
    policy = {}
    for part in header.split(";"):
        words = part.split()
        if words:
            policy[words[0]] = set(words[1:])
    return policy


def test_stripe_card_field_and_3d_secure_popup_are_allowed(csp):
    assert "https://js.stripe.com" in csp["script-src"]          # Stripe.js
    assert "https://js.stripe.com" in csp["frame-src"]           # card field and 3-D Secure pop-up
    assert "https://hooks.stripe.com" in csp["frame-src"]
    assert "https://api.stripe.com" in csp["connect-src"]        # Stripe.js talking to Stripe


def test_google_fonts_stylesheet_is_allowed(csp):
    assert "https://fonts.googleapis.com" in csp["style-src"]


def test_google_fonts_files_are_allowed(csp):
    assert "https://fonts.gstatic.com" in csp["font-src"]


def test_every_font_stylesheet_theme_css_imports_is_allowed(csp):
    with open(os.path.join(PROJECT_ROOT, "static", "css", "theme.css"), encoding="utf-8") as f:
        hosts = set(re.findall(r"@import\s+url\(['\"]?(https://[^/'\")]+)", f.read()))
    assert hosts, "theme.css imports no external stylesheets"
    assert hosts <= csp["style-src"], f"blocked by style-src: {hosts - csp['style-src']}"


def test_policy_still_blocks_other_sites(csp):
    # Adding Google Fonts must not open the policy up to everything.
    assert csp["default-src"] == {"'self'"}
    assert "*" not in csp["style-src"] and "*" not in csp["font-src"] and "*" not in csp["script-src"]
