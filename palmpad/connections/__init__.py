"""The ways a phone can reach the laptop."""

from __future__ import annotations

from typing import Protocol


class Phone(Protocol):
    """A connected phone, whichever way it connected."""

    @property
    def remote(self) -> str: ...

    async def receive(self) -> str | bytes | None:
        """The next message, or None once the phone is gone."""

    async def send_json(self, message: dict) -> None:
        """Raises ConnectionError if the phone is gone."""

    async def close(self) -> None: ...
