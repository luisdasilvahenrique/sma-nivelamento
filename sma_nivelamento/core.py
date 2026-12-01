"""Infraestrutura mínima de SMA: mensagens inspiradas em FIPA-ACL, barramento
assíncrono (asyncio) e classe-base de agente.

Não há dependências externas. Cada agente possui uma caixa de entrada e trata
cada mensagem em uma tarefa própria, o que permite que um agente aguarde a
resposta de outro (request/reply) sem bloquear o recebimento de novas mensagens.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("smne")
_ids = itertools.count(1)


class AgentError(RuntimeError):
    """Resposta 'failure' recebida de outro agente."""


@dataclass
class Message:
    performative: str            # request, inform, cfp, propose, accept, reject, refuse, failure
    sender: str
    receiver: str
    action: str
    content: dict[str, Any] = field(default_factory=dict)
    in_reply_to: str | None = None
    msg_id: str = field(default_factory=lambda: f"m{next(_ids)}")


class MessageBus:
    """Roteia mensagens entre agentes e coleta estatísticas de comunicação."""

    def __init__(self, keep_log: bool = False):
        self.agents: dict[str, "Agent"] = {}
        self.count = 0
        self.by_performative: Counter[str] = Counter()
        self.keep_log = keep_log
        self.trace: list[Message] = []

    def register(self, agent: "Agent") -> None:
        self.agents[agent.name] = agent

    async def send(self, msg: Message) -> None:
        if msg.receiver not in self.agents:
            raise KeyError(f"Agente desconhecido: {msg.receiver}")
        self.count += 1
        self.by_performative[msg.performative] += 1
        if self.keep_log:
            self.trace.append(msg)
        self.agents[msg.receiver].inbox.put_nowait(msg)


class Agent:
    def __init__(self, name: str, bus: MessageBus):
        self.name = name
        self.bus = bus
        self.inbox: asyncio.Queue[Message | None] = asyncio.Queue()
        self._waiting: dict[str, asyncio.Future] = {}
        self._tasks: set[asyncio.Task] = set()
        self._runner: asyncio.Task | None = None
        bus.register(self)

    # ---- ciclo de vida -------------------------------------------------
    def start(self) -> None:
        self._runner = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self.inbox.put_nowait(None)
        if self._runner:
            await self._runner

    async def _loop(self) -> None:
        while True:
            msg = await self.inbox.get()
            if msg is None:
                break
            fut = self._waiting.pop(msg.in_reply_to, None) if msg.in_reply_to else None
            if fut is not None:
                if not fut.done():
                    fut.set_result(msg)
                continue
            task = asyncio.create_task(self._safe_handle(msg))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _safe_handle(self, msg: Message) -> None:
        try:
            await self.handle(msg)
        except Exception as exc:  # noqa: BLE001 - devolve falha ao remetente
            log.exception("%s falhou em %s", self.name, msg.action)
            if msg.performative in ("request", "cfp"):
                await self.reply(msg, "failure", {"error": repr(exc)})

    async def handle(self, msg: Message) -> None:  # pragma: no cover
        raise NotImplementedError

    # ---- comunicação ---------------------------------------------------
    async def tell(self, receiver: str, action: str, content: dict | None = None,
                   performative: str = "inform") -> None:
        await self.bus.send(Message(performative, self.name, receiver, action, content or {}))

    async def reply(self, to: Message, performative: str, content: dict | None = None) -> None:
        await self.bus.send(Message(performative, self.name, to.sender, to.action,
                                    content or {}, in_reply_to=to.msg_id))

    async def request(self, receiver: str, action: str, content: dict | None = None,
                      performative: str = "request", timeout: float = 120.0) -> Message:
        msg = Message(performative, self.name, receiver, action, content or {})
        fut = asyncio.get_running_loop().create_future()
        self._waiting[msg.msg_id] = fut
        await self.bus.send(msg)
        return await asyncio.wait_for(fut, timeout)

    async def call(self, receiver: str, action: str, content: dict | None = None) -> dict:
        """request + espera de resposta; levanta AgentError em 'failure'."""
        resp = await self.request(receiver, action, content)
        if resp.performative == "failure":
            raise AgentError(f"{receiver}.{action}: {resp.content.get('error')}")
        return resp.content
