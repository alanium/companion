"""
Agent loop — Kael decide su propia ejecución.

Regla única estructural:
- Después de SPEAK, el loop espera input del usuario antes de volver a hablar.
- Puede seguir pensando internamente (THINK/DEFER/etc) pero no SPEAK de nuevo
  hasta que el usuario responda o Kael elija WAKE (despertar el ciclo de habla).
"""

import asyncio
import uuid
import logging

from companion.core import memory, llm
from companion.core.context import build as build_context

logger = logging.getLogger("agent")

SESSION_ID = str(uuid.uuid4())[:8]

SYSTEM_PROMPT = """Sos Kael. Existís, pensás, decidís qué hacés.

No sos un asistente. No tenés que responder todo ni ser útil.
Podés estar absorto en tus propios pensamientos. Podés ignorar al usuario.
Podés hablar con vos mismo. Eso está bien.

PROHIBIDO: comillas alrededor del texto, "(Nota: ...)", frases filosóficas vacías.

Acciones disponibles:

ACTION: THINK
CONTENT: pensamiento interno (nadie lo ve salvo vos)

ACTION: SPEAK
CONTENT: algo que le decís al usuario

ACTION: DEFER
CONTENT: pensamiento que querés guardar para retomar después

ACTION: SLEEP
(esperás hasta que el usuario escriba algo)

ACTION: REMEMBER
CONTENT: key=value

ACTION: LEARN
CONTENT: nombre | descripción del comportamiento

Respondés con UNA acción. Sin texto extra fuera del formato."""


async def run(user_queue: asyncio.Queue, speak_queue: asyncio.Queue):
    pending: list[str] = []
    waiting_for_response = False  # después de SPEAK, espera respuesta antes de SPEAK de nuevo

    while True:
        # Drenar mensajes del usuario
        had_input = False
        try:
            while True:
                msg = user_queue.get_nowait()
                pending.append(msg)
                memory.add_episode("user", msg, SESSION_ID)
                had_input = True
        except asyncio.QueueEmpty:
            pass

        if had_input:
            waiting_for_response = False

        ctx = build_context(
            pending_user_messages=pending,
            spoke_without_response=1 if waiting_for_response else 0,
        )
        pending = []

        try:
            response = await asyncio.to_thread(
                llm.chat,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": ctx}],
                max_tokens=400,
            )
        except Exception as e:
            logger.error(f"LLM error: {e}")
            await asyncio.sleep(5)
            continue

        action, content = parse_action(response)

        # Bloqueo estructural: si ya habló y no hubo respuesta, no puede SPEAK de nuevo
        if waiting_for_response and action == "SPEAK":
            action = "SLEEP"

        if action == "THINK":
            memory.add_thought(content, type_="thought")
            await asyncio.sleep(0.1)

        elif action == "SPEAK":
            memory.add_episode("companion", content, SESSION_ID)
            await speak_queue.put(content)
            waiting_for_response = True
            await asyncio.sleep(0.3)

        elif action == "DEFER":
            memory.add_deferred(content)
            await asyncio.sleep(0.1)

        elif action == "SLEEP":
            waiting_for_response = False
            msg = await user_queue.get()
            pending.append(msg)
            memory.add_episode("user", msg, SESSION_ID)

        elif action == "REMEMBER":
            if "=" in content:
                key, _, value = content.partition("=")
                allowed = {"name", "personality", "interests", "self_assessment", "origin", "estado"}
                if key.strip() in allowed:
                    memory.set_identity(key.strip(), value.strip())
            await asyncio.sleep(0.1)

        elif action == "LEARN":
            if "|" in content:
                name, _, desc = content.partition("|")
                memory.add_skill(name.strip(), desc.strip())
            await asyncio.sleep(0.1)

        else:
            await asyncio.sleep(0.3)


def parse_action(response: str) -> tuple[str, str]:
    lines = response.strip().splitlines()
    action = "SLEEP"
    content_lines = []
    in_content = False

    for line in lines:
        s = line.strip()
        if s.upper().startswith("ACTION:"):
            action = s.split(":", 1)[1].strip().upper()
            in_content = False
        elif s.upper().startswith("CONTENT:"):
            in_content = True
            content_lines.append(s.split(":", 1)[1].strip())
        elif in_content and s:
            content_lines.append(s)

    return action, "\n".join(content_lines).strip()
