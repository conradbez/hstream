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


def test_build_static_writes_one_html_file(tmp_path, monkeypatch):  # T-CLI-05
    monkeypatch.chdir(tmp_path)
    (tmp_path / "app.py").write_text("from hstream import hs\nhs.markdown('hi')\n")

    result = CliRunner().invoke(cli, ["build", "app.py", "--static"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "app.html").read_text().startswith("<!DOCTYPE html>")
    assert not (tmp_path / "dist").exists()

    result = CliRunner().invoke(cli, ["build", "app.py", "--static", "-o", "x.html"])
    assert result.exit_code == 0 and (tmp_path / "x.html").exists()

    result = CliRunner().invoke(cli, ["build", "app.py", "--static", "--serve"])
    assert result.exit_code != 0 and "can't be combined" in result.output


def test_build_clipboard_copies_instead_of_writing(tmp_path, monkeypatch):
    import hstream.browser.build as build_module

    monkeypatch.chdir(tmp_path)
    (tmp_path / "app.py").write_text("from hstream import hs\nhs.markdown('hi')\n")
    copied = []
    monkeypatch.setattr(
        build_module, "copy_to_clipboard", lambda text: copied.append(text) or "fake"
    )

    result = CliRunner().invoke(cli, ["build", "app.py", "--static", "--clipboard"])
    assert result.exit_code == 0, result.output
    assert copied and copied[0].startswith("<!DOCTYPE html>")
    assert "clipboard" in result.output and not (tmp_path / "app.html").exists()
