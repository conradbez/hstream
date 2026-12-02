"""CLI (T-CLI-03, T-CLI-04)."""

from click.testing import CliRunner

from hstream.cli import cli


def test_deploy_writes_dockerfile(tmp_path, monkeypatch):  # T-CLI-03
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["deploy", "app.py"])
    assert result.exit_code == 0, result.output
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert "pip install hstream" in dockerfile
    assert 'CMD ["hstream", "run", "app.py"]' in dockerfile
    assert "ENV PORT=8000" in dockerfile  # binds 0.0.0.0 inside the container


def test_deploy_quotes_paths_with_spaces(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    CliRunner().invoke(cli, ["deploy", "my app.py"])
    assert (
        'CMD ["hstream", "run", "my app.py"]' in (tmp_path / "Dockerfile").read_text()
    )


def test_init_copies_the_packaged_example(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["init"])
    assert result.exit_code == 0, result.output
    assert "from hstream import hs" in (tmp_path / "example.py").read_text()
    again = CliRunner().invoke(cli, ["init"])
    assert again.exit_code != 0 and "already exists" in again.output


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
