import typer

from dataset_doctor.commands import analyze


app = typer.Typer(
    name="dataset-doctor",
    help="Scientific dataset inspection and quality analysis tool."
)


app.command()(analyze.analyze)


def main():
    app()


if __name__ == "__main__":
    main()