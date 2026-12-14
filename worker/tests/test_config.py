from worker import load_config


def test_config_file_overrides_defaults(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("copies = 7\n", encoding="utf-8")
    cfg = load_config(f)
    assert cfg["copies"] == 7
    assert cfg["max_rounds"] == 3


def test_missing_config_uses_defaults(tmp_path):
    assert load_config(tmp_path / "none.toml")["copies"] == 5
