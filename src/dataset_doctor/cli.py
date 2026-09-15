import typer
from rich.console import Console


app = typer.Typer()

console = Console()


@app.command()
def hello():
    """
    Say hello.
    """

    console.print(
        "Dataset Doctor is alive!"
    )


if __name__ == "__main__":
    app()