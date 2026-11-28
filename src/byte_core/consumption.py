"""Offline handoff to an explicit local fake, with fresh authorization per call.

The prepare snapshot ends before handoff: this is not atomic delivery-time ACL
enforcement, exactly-once execution, or real business/model resume.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any
from uuid import uuid4

from .history import HistoryStore


class LocalFakeConsumer:
    """Explicit synchronous test consumer, no adapters, plugins or networking.

    Entry evidence records actual arguments before optional local failure or
    mutation. Copies returned by calls cannot modify that original evidence.
    """

    def __init__(self, *, behavior: str = "accept", mutate_messages: bool = False):
        if behavior not in {"accept", "raise", "invalid_status", "wrong_attempt"}:
            raise ValueError("unsupported local fake behavior")
        self.behavior = behavior
        self.mutate_messages = mutate_messages
        self._calls: list[dict[str, Any]] = []

    @property
    def calls(self) -> list[dict[str, Any]]:
        return deepcopy(self._calls)

    def consume(self, attempt_id: str, messages: list[dict[str, str]]) -> dict[str, str]:
        self._calls.append({"attempt_id": deepcopy(attempt_id), "messages": deepcopy(messages)})
        if self.mutate_messages:
            messages.clear()
        if self.behavior == "raise":
            raise RuntimeError("local synthetic consumer error")
        if self.behavior == "invalid_status":
            return {"status": "rejected", "attempt_id": attempt_id}
        if self.behavior == "wrong_attempt":
            return {"status": "accepted", "attempt_id": attempt_id + "-different"}
        return {"status": "accepted", "attempt_id": attempt_id}


class LocalConsumption:
    def __init__(self, history_store: HistoryStore, consumer: LocalFakeConsumer):
        if not isinstance(consumer, LocalFakeConsumer):
            raise TypeError("only the explicit local fake consumer is supported")
        self.history = history_store
        self.consumer = consumer
        self._attempts: list[dict[str, Any]] = []

    @property
    def attempts(self) -> list[dict[str, Any]]:
        """Controlled local diagnostics, not an end-user history API."""
        return deepcopy(self._attempts)

    def _finish(self, attempt_id: str, result: dict[str, Any]) -> dict[str, Any]:
        self._attempts.append({"attempt_id": attempt_id, **deepcopy(result)})
        return deepcopy(result)

    @staticmethod
    def _valid_prepared(value: Any) -> bool:
        if not isinstance(value, dict) or set(value) != {"status", "messages"} or value["status"] != "prepared":
            return False
        messages = value["messages"]
        if not isinstance(messages, list) or not messages or len(messages) % 2:
            return False
        return all(isinstance(m, dict) and set(m) == {"role", "content"}
                   and m["role"] == ("user" if i % 2 == 0 else "assistant")
                   and isinstance(m["content"], str) and bool(m["content"].strip())
                   for i, m in enumerate(messages))

    def consume(self, session_id: str, *, current_principal_id: str | None,
                current_read_scopes: list[str] | None, now: str) -> dict[str, Any]:
        attempt_id = uuid4().hex
        # Copy all caller inputs at entry, not cached scopes from a prior call.
        session, principal, scopes, clock = deepcopy((session_id, current_principal_id, current_read_scopes, now))
        prepare_failed = {"status": "failed", "stage": "prepare", "consumer_attempted": False, "outcome": "not_attempted"}
        try:
            prepared = self.history.prepare_resume_context(session, current_principal_id=principal,
                                                            current_read_scopes=scopes, now=clock)
            if prepared == {"status": "unavailable"}:
                return self._finish(attempt_id, {"status": "unavailable", "consumer_attempted": False})
            if not self._valid_prepared(prepared) or self.history.connection.in_transaction:
                return self._finish(attempt_id, prepare_failed)
            messages = deepcopy(prepared["messages"])
        except Exception:
            # No exception text, session ID, record ID, or old successful payload.
            return self._finish(attempt_id, prepare_failed)
        try:
            # No database transaction is held while local consumer code executes.
            receipt = self.consumer.consume(attempt_id, deepcopy(messages))
            if (isinstance(receipt, dict) and set(receipt) == {"status", "attempt_id"}
                    and receipt["status"] == "accepted" and receipt["attempt_id"] == attempt_id):
                return self._finish(attempt_id, {"status": "local_consumed", "attempt_id": attempt_id, "consumer_attempted": True})
        except Exception:
            pass
        # Delivery may already have occurred: never report this as zero attempts.
        return self._finish(attempt_id, {"status": "failed", "stage": "consumer", "consumer_attempted": True, "outcome": "unconfirmed"})
