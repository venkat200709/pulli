from pulli.assembly import sandbox
from pulli.library import Library
from pulli.live.emulators import chosen
from pulli.live.news import News
from pulli.live.sources import sources
from pulli.live.stacks import Stacks
from pulli.live.watches import Watches
from pulli.live.watchroom import DockerWatchroom, RemoteWatchroom, Watchroom
from pulli.live.work import Live
from pulli.pipeline import Tools
from pulli.settings import Settings
from pulli.store import Store


def watchroom(settings: Settings) -> Watchroom:
    if settings.runner_socket:
        return RemoteWatchroom(str(settings.runner_socket))
    return DockerWatchroom(settings.sandbox_image, chosen(settings))


def news(settings: Settings, store: Store, library: Library) -> News:
    return News(store, library, sources(settings.github_token.get_secret_value(), settings.connected))


def at_work(settings: Settings, store: Store, given: Tools) -> Live:
    return Live(
        stacks=Stacks(store, given.library),
        watches=Watches(store),
        sandbox=sandbox(settings),
        room=watchroom(settings),
        model=given.model,
        news=news(settings, store, given.library) if settings.news else None,
        webhook=settings.webhook_url.get_secret_value(),
        site=settings.public_url,
        look_seconds=settings.look_seconds,
    )
