import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "agent"))

import main as agent_main  # noqa: E402


def test_version_comparison_detects_newer_release():
    assert agent_main.is_newer("1.2.0", "1.1.9") is True
    assert agent_main.is_newer("1.1.0", "1.1.0") is False
    assert agent_main.is_newer("1.10.0", "1.9.0") is True


def test_update_is_installed_only_when_sha256_matches(tmp_path):
    payload = b"print('nueva version')\n"
    good_hash = hashlib.sha256(payload).hexdigest()
    target = tmp_path / "main.py"
    target.write_text("print('vieja')\n", encoding="utf-8")

    assert agent_main.verify_and_install(payload, good_hash, target) is True
    assert target.read_bytes() == payload


def test_tampered_update_is_rejected_and_old_file_kept(tmp_path):
    target = tmp_path / "main.py"
    target.write_text("print('vieja')\n", encoding="utf-8")
    wrong_hash = hashlib.sha256(b"otra cosa").hexdigest()

    assert agent_main.verify_and_install(b"print('maliciosa')\n", wrong_hash, target) is False
    assert target.read_text(encoding="utf-8") == "print('vieja')\n"


def test_missing_hash_never_installs(tmp_path):
    target = tmp_path / "main.py"
    target.write_text("print('vieja')\n", encoding="utf-8")
    assert agent_main.verify_and_install(b"print('nueva')\n", "", target) is False
    assert target.read_text(encoding="utf-8") == "print('vieja')\n"
