"""CLI (T-CLI-03, T-CLI-04)."""

from click.testing import CliRunner

from hstream.cli import cli


def test_deploy_writes_dockerfile(tmp_path, monkeypatch):  # T-CLI-03
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["deploy", "app.py"])
    assert result.exit_code == 0, result.output
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert "pip install hstream" in dockerfile
    assert "CMD hstream run app.py" in dockerfile


def test_deploy_refuses_to_overwrite(tmp_path, monkeypatch):  # T-CLI-03
    monkeypatch.chdir(tmp_path)
    (tmp_path / "Dockerfile").write_text("KEEP")
    result = CliRunner().invoke(cli, ["deploy", "app.py"])
    assert result.exit_code != 0
    assert "can't over write" in result.output
    assert (tmp_path / "Dockerfile").read_text() == "KEEP"


def test_eject_is_not_a_command():  # T-CLI-04
    result = CliRunner().invoke(cli, ["eject"])
    assert result.exit_code != 0
    assert "No such command" in result.output
