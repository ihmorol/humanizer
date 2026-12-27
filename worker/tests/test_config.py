import os
from pathlib import Path

import pytest

from worker import DEFAULTS, ROOT, load_config, read_secret
from worker.tests.conftest import AS_SHIPPED


def test_config_file_overrides_defaults(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("copies = 7\n", encoding="utf-8")
    cfg = load_config(f)
    assert cfg["copies"] == 7
    assert cfg["max_rounds"] == 3


def test_missing_config_uses_defaults(tmp_path):
    assert load_config(tmp_path / "none.toml")["copies"] == 5


def test_unknown_setting_is_an_error(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('supabase_ulr = "https://x.supabase.co"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="supabase_ulr"):
        load_config(f)


def test_new_settings_have_defaults(tmp_path):
    cfg = load_config(tmp_path / "none.toml")
    assert cfg["supabase_url"] == ""
    assert cfg["retention_days"] == 14
    # Outside the project: Claude may write only in the job folder, never in the project.
    jobs = Path(AS_SHIPPED["jobs_dir"]).resolve()
    assert not jobs.is_relative_to(ROOT)
    assert not jobs.is_relative_to(Path.home() / ".humanizer")  # Read-denied to Claude
    assert AS_SHIPPED["secret_key_file"].endswith("supabase_secret_key")


def test_no_test_uses_the_live_folders_of_this_pc(tmp_path):
    # queue.main() with a config that names no jobs_dir made a list in the real ~/humanizer-jobs.
    live = {name for name, value in AS_SHIPPED.items() if isinstance(value, str) and value.startswith(str(Path.home()))}
    assert live >= {"jobs_dir", "browser_profile", "secret_key_file", "smtp_password_file", "anthropic_key_file"}
    for name in live:
        assert Path(DEFAULTS[name]).is_relative_to(tmp_path)
        assert Path(load_config(tmp_path / "none.toml")[name]).is_relative_to(tmp_path)


def test_secret_is_read_and_stripped(tmp_path):
    f = tmp_path / "key"
    f.write_text("sb_secret_abc\n", encoding="utf-8")
    assert read_secret({"secret_key_file": str(f)}) == "sb_secret_abc"


@pytest.mark.skipif(os.name != "posix", reason="Windows keeps a user's files private by itself")
def test_a_key_file_that_others_can_read_is_closed(tmp_path):
    f = tmp_path / "key"
    f.write_text("sb_secret_abc\n", encoding="utf-8")
    f.chmod(0o644)
    read_secret({"secret_key_file": str(f)})
    assert f.stat().st_mode & 0o777 == 0o600


def test_secret_inside_the_project_is_refused():
    with pytest.raises(ValueError, match="inside the project folder"):
        read_secret({"secret_key_file": str(ROOT / "worker" / "key.txt")})


def test_missing_or_empty_secret(tmp_path):
    with pytest.raises(ValueError, match="no Supabase secret key"):
        read_secret({"secret_key_file": str(tmp_path / "nope")})
    (tmp_path / "empty").write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="is empty"):
        read_secret({"secret_key_file": str(tmp_path / "empty")})


def test_the_engine_chain_has_defaults(tmp_path):
    cfg = load_config(tmp_path / "none.toml")
    assert cfg["fusion_engines"] == ["claude"]
    assert cfg["engine_cooldown_minutes"] == 60
    assert cfg["engines"] == {}


@pytest.mark.parametrize("text, bad", [
    ('fusion_engines = ["claude", "gpt-free"]\n', "gpt-free"),
    ('[engines.gpt-free]\ncmd = ["x"]\n', "gpt-free"),
    ('[engines.claude]\nfallback_model = "small"\n', "fallback_model"),
    ('fusion_engines = []\n', "fusion_engines"),
])
def test_unknown_engine_names_are_refused(tmp_path, text, bad):
    f = tmp_path / "c.toml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=bad):
        load_config(f)


def test_the_example_config_loads():
    cfg = load_config(ROOT / "worker" / "config.example.toml")
    assert cfg["fusion_engines"] == ["claude"]


def test_other_secrets_follow_the_same_rules(tmp_path):
    with pytest.raises(ValueError, match="inside the project folder"):
        read_secret({"smtp_password_file": str(ROOT / "mail.txt")}, "smtp_password_file", "mail password")
    with pytest.raises(ValueError, match="no mail password"):
        read_secret({"smtp_password_file": str(tmp_path / "none")}, "smtp_password_file", "mail password")


def test_budgets_have_defaults(tmp_path):
    cfg = load_config(tmp_path / "none.toml")
    assert (cfg["max_fuse_calls_per_chunk"], cfg["max_scans_per_order"]) == (6, 0)
