import asyncio
import sys

from pulli.recorded import record
from pulli.settings import Settings
from pulli.store import Store


async def main() -> None:
    settings = Settings()
    store = Store(settings.database_url)
    for run in sys.argv[1:]:
        print(run, await record(settings.demo_dir, store, run), "files")
    await store.close()


asyncio.run(main())
