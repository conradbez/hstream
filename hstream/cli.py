import json
import os
import shutil
from pathlib import Path

import click

from hstream.run import run_server

EXAMPLE_APP = Path(__file__).parent / "examples" / "example.py"


@click.group()
def cli():
    pass


@click.command()
@click.argument("file", type=click.Path())
def run(file):
    """Serve FILE as a web app."""
    click.echo("Running server...")
    run_server(Path(file))


@click.command()
def init():
    """Write an example app to ./example.py."""
    target = Path("example.py")
    if target.exists():
        click.echo(click.style("example.py already exists", fg="red"), err=True)
        raise SystemExit(1)
    shutil.copyfile(EXAMPLE_APP, target)
    click.echo("Initialized example.py")
    click.echo("Now run:")
    click.echo(click.style("     hstream run example.py", fg="green"))


@click.command()
@click.argument("file", required=False)
def deploy(file=None):
    """Write a Dockerfile that serves FILE."""
    if not file:
        file = click.prompt(
            "Enter the file containing the hstream app you want to deploy ",
            default="./app.py",
        )
    if Path("Dockerfile").exists():
        click.echo(
            click.style("Dockerfile already exist - can't over write", fg="red"),
            err=True,
        )
        raise SystemExit(1)
    Path("Dockerfile").write_text(
        DOCKERFILE.format(command=json.dumps(["hstream", "run", file]))
    )

    click.echo("Dockerfile created successfully")
    click.echo(
        "Set HS_SECRET_KEY in your host's environment (any long random string) "
        "so open pages keep their state across restarts."
    )
    click.echo("""We recommend deploying on Railway using the below""")
    click.echo(
        """If you don't have an account create one (free):
                https://railway.app?referralCode=1OLHEp"""
    )
    click.echo(
        click.style(
            f"""
                {"brew install railway" if shutil.which("brew") else "Follow: https://docs.railway.app/guides/cli for install railway cli"}
                railway login
                railway link
                railway up""",
            fg="green",
        )
    )


@click.command()
@click.argument("file", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "-o",
    "--out",
    default=None,
    help="Output directory (default: dist), or the file name with --static "
    "(default: FILE with .html).",
)
@click.option(
    "-r",
    "--requirement",
    "requirements",
    multiple=True,
    help="Extra package for micropip to install, or a requirements .txt file "
    "(repeatable). A requirements.txt next to FILE is used automatically. "
    "Packages Pyodide ships, like pandas and matplotlib, are picked up from "
    "your imports.",
)
@click.option("--serve", is_flag=True, help="Serve the build after building it.")
@click.option("--port", default=8000, show_default=True, type=int)
@click.option(
    "--static",
    is_flag=True,
    help="Write one self-contained HTML file instead of a directory.",
)
@click.option(
    "--clipboard",
    is_flag=True,
    help="Copy the single-file HTML to the clipboard instead of writing it "
    "(implies --static).",
)
def build(file, out, requirements, serve, port, static, clipboard):
    """Build FILE into a static site that runs entirely in the browser (Pyodide)."""
    from hstream.browser.build import build as build_static
    from hstream.browser.build import (
        build_single_file,
        collect_requirements,
        copy_to_clipboard,
    )
    from hstream.browser.build import serve as serve_static

    requirements, files = collect_requirements(Path(file), requirements)
    for name in files:
        click.echo(f"Using packages from {name}: {', '.join(requirements) or '(none)'}")

    if static or clipboard:
        if serve:
            raise click.UsageError(
                "--serve can't be combined with --static/--clipboard."
            )
        html = build_single_file(Path(file), requirements=requirements)
        size = f"{len(html.encode()) / 1024:.0f} KB"
        if clipboard:
            try:
                tool = copy_to_clipboard(html)
            except Exception as error:
                raise click.ClickException(str(error)) from error
            click.echo(f"Copied single-file app to the clipboard ({size}, via {tool}).")
            if out is None:
                return
        target = Path(out or Path(file).with_suffix(".html").name)
        target.write_text(html)
        click.echo(f"Wrote single-file app to {target} ({size}). Open it in a browser.")
        return

    out_dir = build_static(Path(file), Path(out or "dist"), requirements=requirements)
    click.echo(f"Built browser app into {out_dir}/")
    if serve:
        serve_static(out_dir, int(os.environ.get("PORT", port)), script=Path(file))
    else:
        click.echo("Serve it with any static file server, e.g.:")
        click.echo(click.style(f"     hstream build {file} --serve", fg="green"))


cli.add_command(build)
cli.add_command(deploy)
cli.add_command(run)
cli.add_command(init)


DOCKERFILE = """\
FROM python:3.12-slim
WORKDIR /code
RUN pip install --upgrade pip
RUN pip install hstream
# RUN pip install -r requirements.txt # uncomment if you have a requirements.txt
# COPY requirements.txt /code/
COPY . /code/
ENV PORT=8000
EXPOSE 8000
CMD {command}
"""

if __name__ == "__main__":
    cli()
