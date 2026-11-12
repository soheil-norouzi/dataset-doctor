import typer

from dataset_doctor import __version__
from dataset_doctor.commands import analyze as analyze_command
from dataset_doctor.commands import document as document_command

app = typer.Typer(
    name="dataset-doctor",
    help="Scientific dataset inspection and quality analysis tool.",
    no_args_is_help=True,
)


@app.command()
def version() -> None:
    """
    Show the Dataset Doctor version.
    """
    typer.echo(f"Dataset Doctor v{__version__}")


# ``analyze`` lives in its own module: the command layer is where orchestration
# belongs, while ``cli.py`` stays an entry point that only wires things up.
app.command(name="analyze")(analyze_command.analyze)
app.command(name="document")(document_command.document)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
