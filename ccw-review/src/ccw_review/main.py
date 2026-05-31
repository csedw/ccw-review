"""Entry point for ccw-review CLI."""

from .cli.app import app


def main() -> None:
    """Run the ccw-review CLI."""
    app()


if __name__ == "__main__":
    main()
