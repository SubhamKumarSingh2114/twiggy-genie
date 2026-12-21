import asyncio
import logging
from typing import Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import settings
from app.models import Order, OrderStatusHistory

logger = logging.getLogger(__name__)

NEXT_STATUS = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}


async def advance_eligible_orders(session_maker: async_sessionmaker) -> int:
    """
    Advance all eligible orders by one lifecycle step using conditional updates.
    Returns the number of orders advanced.
    """
    advanced = 0
    async with session_maker() as db:
        eligible = (
            await db.execute(
                select(Order.id, Order.status).where(Order.status.in_(list(NEXT_STATUS.keys())))
            )
        ).all()

        for order_id, current_status in eligible:
            next_status = NEXT_STATUS.get(current_status)
            if not next_status:
                continue
            res = await db.execute(
                update(Order)
                .where(Order.id == order_id, Order.status == current_status)
                .values(status=next_status)
            )
            if res.rowcount == 1:
                db.add(
                    OrderStatusHistory(
                        order_id=order_id,
                        status=next_status,
                        note=f"Simulated transition from {current_status} to {next_status}",
                    )
                )
                advanced += 1

        if advanced > 0:
            await db.commit()
    return advanced


class LifecycleSimulator:
    def __init__(self, session_maker: async_sessionmaker, interval_seconds: Optional[float] = None):
        self.session_maker = session_maker
        self.interval_seconds = interval_seconds or settings.ORDER_LIFECYCLE_INTERVAL_SECONDS
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                await advance_eligible_orders(self.session_maker)
            except Exception:
                logger.exception("Error in order lifecycle simulator tick")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
            except asyncio.TimeoutError:
                pass

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None and not self._task.done():
            self._stop_event.set()
            await self._task
            self._task = None
