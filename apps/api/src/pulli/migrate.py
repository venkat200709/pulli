import time
from importlib.resources import files

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from psycopg.errors import LockNotAvailable
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from pulli.settings import Settings

TRIES, PAUSE_SECONDS = 6, 5.0


def config(url: str) -> Config:
    found = Config()
    found.set_main_option("script_location", str(files("pulli").joinpath("migrations")))
    found.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return found


def from_a_newer_version(url: str) -> bool:
    known = {item.revision for item in ScriptDirectory.from_config(config(url)).walk_revisions()}
    with create_engine(url).connect() as connection:
        return not set(MigrationContext.configure(connection).get_current_heads()) <= known


def migrate(url: str, pause: float = PAUSE_SECONDS) -> None:
    if from_a_newer_version(url):
        return print("The database is from a newer version. Newer versions only add to it, so it stays as it is")
    for left in reversed(range(TRIES)):
        try:
            return command.upgrade(config(url), "head")
        except OperationalError as error:
            if not left or not isinstance(error.orig, LockNotAvailable):
                raise
            time.sleep(pause)


if __name__ == "__main__":
    migrate(Settings().database_url)
