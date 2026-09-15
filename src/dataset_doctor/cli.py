import typer
from rich.console import Console


app = typer.Typer(
    name="dataset-doctor",
    help="A scientific dataset inspection and quality analysis tool."
)

console = Console()


@app.command()
def hello():
    """
    Test command to verify the CLI works.
    """

    console.print(
        "Dataset Doctor is alive!"
    )


@app.command()
def version():
    """
    Show Dataset Doctor version.
    """

    console.print(
        "Dataset Doctor v0.1.0"
    )


def main():
    app()


if __name__ == "__main__":
    main()