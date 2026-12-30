from collections.abc import AsyncIterator
from datetime import UTC, date, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from pulli.models.base import Finished, Model, ModelInfo, ModelUnavailable, Prompt
from pulli.settings import Settings
from pulli.store import Base, Store

LONGEST_ANSWER = 3072
LONG_PROMPT = 20_000
CALLS_IN_A_RUN = 4


class SpendingRow(Base):
    __tablename__ = "spending"

    day: Mapped[date] = mapped_column(primary_key=True)
    dollars: Mapped[float]


class BudgetSpent(ModelUnavailable):
    next_step = "Continue it tomorrow. A new day starts at midnight UTC."


def today() -> date:
    return datetime.now(UTC).date()


class Budget:
    def __init__(self, store: Store, settings: Settings) -> None:
        self.store = store
        self.most = settings.day_dollars if settings.model_host == "openai" else 0.0
        self.prompt_price = settings.price_prompt / 1e6
        self.answer_price = settings.price_answer / 1e6

    def cost(self, read: int, written: int) -> float:
        return read * self.prompt_price + written * self.answer_price

    async def reserve(self, dollars: float) -> date | None:
        day, left = today(), self.most - dollars
        if left < 0:
            return None
        fresh = insert(SpendingRow).values(day=day, dollars=dollars)
        added = fresh.on_conflict_do_update(
            index_elements=["day"], set_={"dollars": SpendingRow.dollars + dollars}, where=SpendingRow.dollars <= left
        )
        async with self.store.session.begin() as session:
            return await session.scalar(added.returning(SpendingRow.day))

    async def settle(self, day: date, reserved: float, real: float) -> None:
        async with self.store.session.begin() as session:
            changed = SpendingRow.dollars + (real - reserved)
            await session.execute(update(SpendingRow).where(SpendingRow.day == day).values(dollars=changed))

    async def pays_a_run(self) -> bool:
        if not self.most:
            return True
        async with self.store.session() as session:
            spent = await session.scalar(select(SpendingRow.dollars).where(SpendingRow.day == today())) or 0.0
        return spent + CALLS_IN_A_RUN * self.cost(LONG_PROMPT, LONGEST_ANSWER) <= self.most


class Metered:
    def __init__(self, model: Model, budget: Budget) -> None:
        self.model, self.budget = model, budget

    async def info(self) -> ModelInfo:
        return await self.model.info()

    async def stream(self, prompt: Prompt) -> AsyncIterator[str | Finished]:
        worst = self.budget.cost(len(f"{prompt.system}{prompt.user}{prompt.answer}".encode()), LONGEST_ANSWER)
        day = await self.budget.reserve(worst)
        if day is None:
            raise BudgetSpent("The model has used up what it may cost in one day")
        async for piece in self.model.stream(prompt):
            if isinstance(piece, Finished) and piece.prompt_tokens:
                await self.budget.settle(day, worst, self.budget.cost(piece.prompt_tokens, piece.output_tokens))
            yield piece
