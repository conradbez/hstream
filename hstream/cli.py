import json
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
        "so sessions survive restarts."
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
