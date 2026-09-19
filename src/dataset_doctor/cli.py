import typer

from dataset_doctor.commands import analyze


app = typer.Typer(
    name="dataset-doctor",
    help="Scientific dataset inspection and quality analysis tool."
)


@app.command()
def version():
    """
    Show Dataset Doctor version.
    """

    typer.echo("Dataset Doctor v0.1.0")


app.command(name="analyze")(analyze.analyze)


def main():
    app()


if __name__ == "__main__":
    main()