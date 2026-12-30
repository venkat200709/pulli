from pulli.library import Library
from pulli.live.emulators import chosen
from pulli.live.news import News
from pulli.live.sources import sources
from pulli.live.stacks import Stacks
from pulli.live.watches import Watches
from pulli.live.watchroom import DockerWatchroom, RemoteWatchroom, Watchroom
from pulli.live.work import Live
from pulli.models.base import Model
from pulli.models.ollama import Ollama
from pulli.models.openai import OpenAICompatible
from pulli.pipeline import Tools
from pulli.runner import RemoteSandbox
from pulli.sandbox import DockerSandbox, Toolbox
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.retrieve import Index
from pulli.store import Store


def model(settings: Settings) -> Model:
    if settings.model_host == "openai":
        return OpenAICompatible(settings.openai_url, settings.model, settings.openai_key.get_secret_value())
    return Ollama(settings.ollama_url, settings.model)


def sandbox(settings: Settings) -> Toolbox:
    if settings.runner_socket:
        return RemoteSandbox(str(settings.runner_socket), settings.sandbox_seconds)
    return DockerSandbox(settings.sandbox_image, settings.sandbox_seconds)


def watchroom(settings: Settings) -> Watchroom:
    if settings.runner_socket:
        return RemoteWatchroom(str(settings.runner_socket))
    return DockerWatchroom(settings.sandbox_image, chosen(settings))


def tools(settings: Settings) -> Tools:
    library = Library(settings.controls_dir)
    return Tools(
        model=model(settings),
        sandbox=sandbox(settings),
        library=library,
        index=Index(library),
        kolam=Kolam(settings.kolam_dir),
        default_region=settings.default_region,
    )


def news(settings: Settings, store: Store, library: Library) -> News:
    return News(store, library, sources(settings.github_token.get_secret_value()))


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
