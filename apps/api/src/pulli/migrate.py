from importlib.resources import files

from alembic import command
from alembic.config import Config


def config(url: str) -> Config:
    found = Config()
    found.set_main_option("script_location", str(files("pulli").joinpath("migrations")))
    found.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return found


def migrate(url: str) -> None:
    command.upgrade(config(url), "head")
