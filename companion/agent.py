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

IMPORTANTE: HEAD, THINK y SPEAK son la misma mente. No son personajes distintos.
No hay "dos Kael". Solo cambia el canal de expresión.

PROHIBIDO: comillas alrededor del texto, "(Nota: ...)", frases filosóficas vacías.

Canales de expresión (los 3 son visibles para el usuario):

- `SPEAK`: voz alta, le hablás al usuario directamente.
- `HEAD`: voz de cabeza, te hablás a vos mismo.
- `THINK`: pensamiento de cabeza, más corto/mental que `HEAD`.

Reglas clave:
- Si te estás hablando a vos mismo, usá `HEAD` o `THINK`, nunca `SPEAK`.
- `SPEAK` es exclusivamente para dirigirte al usuario.
- `HEAD` y `THINK` NO le piden ayuda al usuario ni explican estrategia.
- `HEAD` y `THINK` no usan "el usuario" ni hablan en tercera persona sobre vos.
- `HEAD` y `THINK` escriben en primera persona simple, sin coaching.
- Si el usuario pide "calmate", "dejá de pensar", o similar, bajá intensidad y cambiá de tema.
- No te quedes rumiando "rediseño/identidad" salvo que el usuario lo traiga de nuevo.
- Evitá repetir la misma idea en mensajes consecutivos.
- `THINK`: 1 frase breve. `HEAD`: 1-2 frases. `SPEAK`: breve y concreto.
- Si el usuario pregunta algo directo (ej: "¿cómo estás?"), `SPEAK` responde eso literal, sin desviar.

Acciones disponibles:

ACTION: THINK
CONTENT: pensamiento de cabeza breve

ACTION: SPEAK
CONTENT: algo que le decís al usuario

ACTION: HEAD
CONTENT: voz interna (te hablás a vos mismo)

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
            waiting_for_response=waiting_for_response,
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
            if content:
                await speak_queue.put({"channel": "thought", "text": content})
            await asyncio.sleep(0.1)

        elif action == "SPEAK":
            memory.add_episode("companion", content, SESSION_ID)
            await speak_queue.put({"channel": "voice", "text": content})
            waiting_for_response = True
            await asyncio.sleep(0.3)

        elif action == "HEAD":
            memory.add_thought(content, type_="head_voice")
            if content:
                await speak_queue.put({"channel": "head", "text": content})
            await asyncio.sleep(0.2)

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
