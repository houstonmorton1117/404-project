#added by rochele
from pathlib import Path
import re


# Find requirements.txt in the main project folder
PROJECT_ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS_FILE = PROJECT_ROOT / "requirements.txt"


def get_package_versions():
    """Read pinned package versions from requirements.txt."""
    versions = {}

    with open(REQUIREMENTS_FILE, encoding="utf-8") as file:
        for line in file:
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s;]+)", line)

            if match:
                package = match.group(1).lower().replace("_", "-")
                versions[package] = match.group(2)

    return versions


def test_werkzeug_is_pinned_to_fixed_version():
    versions = get_package_versions()

    assert versions.get("werkzeug") == "3.1.9"


def test_pytest_is_pinned_to_fixed_version():
    versions = get_package_versions()

    assert versions.get("pytest") == "9.0.3"


def test_requirements_file_exists():
    assert REQUIREMENTS_FILE.is_file()
