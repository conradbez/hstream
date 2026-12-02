import shutil
from pathlib import Path

import click

from hstream.run import run_server


@click.group()
def cli():
    pass


@click.command()
@click.argument(
    "file",
    type=click.Path(),
)
def run(file=Path("./app.py")):
    click.echo("Running server...")
    file = Path(file)
    run_server(file)


@click.command()
def init():
    import urllib.request

    url = "https://raw.githubusercontent.com/conradbez/hstream/main/demo/example.py"
    response = urllib.request.urlopen(url)
    content = response.read().decode()
    if example := Path("example.py"):
        if example.exists():
            click.echo(
                click.style("example.py already exists", fg="red"),
                err=True,
            )
            return
    with open("example.py", "w") as f:
        f.write(content)

    click.echo("Initialized example.py")
    click.echo("Now run:")
    click.echo(click.style("     hstream run example.py", fg="green"))


@click.command()
@click.argument("file", default=False)
def deploy(file=False):
    if not file:
        file = click.prompt(
            "Enter the file containing the hstream app you want to deploy ",
            default="./app",
        )
    if Path("Dockerfile").exists():
        click.echo(
            click.style("Dockerfile already exist - can't over write", fg="red"),
            err=True,
        )
        return
    else:
        with open("Dockerfile", "w") as f:
            f.write(DOCKERFILE.format(filename=file))

    click.echo("Dockerfile created successfully")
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


if __name__ == "__main__":
    cli()


DOCKERFILE = """
FROM python:3.11-slim
WORKDIR /code
RUN pip install --upgrade pip
RUN pip install hstream
# RUN pip install -r requirements.txt # uncomment if you have a requirements.txt
# COPY requirements.txt /code/
COPY . /code/
CMD hstream run {filename}
"""
