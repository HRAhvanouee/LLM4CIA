from unittest.mock import Mock

import pytest

from llm4cia import cli


@pytest.mark.parametrize("explicit_config", [False, True])
def test_cli_resolves_configuration_and_starts_a_local_server(tmp_path, monkeypatch, explicit_config):
    settings_dir = tmp_path
    args = []
    if explicit_config:
        settings_dir = tmp_path / "settings"
        settings_dir.mkdir()
        args = ["--config-dir", str(settings_dir), "--port", "8080"]
    (settings_dir / ".env.local").write_text("GRAPH_FILES=local.ttl\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GRAPH_FILES", raising=False)
    app = Mock()
    app_factory = Mock(return_value=app)
    monkeypatch.setattr(cli, "create_app", app_factory)

    cli.main(args)

    settings = app_factory.call_args.kwargs["settings"]
    assert settings.graph_files == ((settings_dir / "local.ttl").resolve(),)
    app.run.assert_called_once_with(host="127.0.0.1", port=8080 if explicit_config else 1992, debug=False)


def test_cli_reports_invalid_settings_before_startup(tmp_path, monkeypatch, capsys):
    (tmp_path / ".env.local").write_text("SHOW_EVIDENCE_DETAILS=invalid\n", encoding="utf-8")
    monkeypatch.delenv("SHOW_EVIDENCE_DETAILS", raising=False)

    with pytest.raises(SystemExit) as error:
        cli.main(["--config-dir", str(tmp_path)])

    assert error.value.code == 2
    assert "SHOW_EVIDENCE_DETAILS" in capsys.readouterr().err
