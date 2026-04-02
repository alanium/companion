"""
Conversation loop — arquitectura completamente async.

- El usuario puede mandar mensajes cuando quiera, sin esperar respuesta.
- Kael procesa en background y responde cuando termina.
- Kael puede mandar mensajes sin que el usuario hable (inner loop).
- Input y output son completamente independientes.
"""

import re
import uuid
import asyncio
import logging
from datetime import datetime

from prompt_toolkit import PromptSession
from prompt_toolkit import print_formatted_text
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.patch_stdout import patch_stdout

from companion.core import memory, llm
from companion.core.identity import build_system_prompt

logger = logging.getLogger("conversation")

ALLOWED_IDENTITY_KEYS = {"name", "personality", "interests", "self_assessment", "origin", "estado"}
UPDATE_PATTERN = re.compile(r'\[?UPDATE:\s*(\w+)\s*=\s*([^\]\n]+)\]?', re.IGNORECASE)

# Queues globales — compartidas con el inner loop
outbox: asyncio.Queue = None
display_queue: asyncio.Queue = None


def get_outbox() -> asyncio.Queue:
    return outbox


# ── Display ───────────────────────────────────────────────────────────────────

def show_companion(text: str, name: str):
    print_formatted_text(HTML(f"\n<b><ansicyan>{name}</ansicyan></b>"))
    print_formatted_text(HTML(f"{_escape(text)}\n"))


def show_system(text: str):
    print_formatted_text(HTML(f"<ansibrightblack>{_escape(text)}</ansibrightblack>"))


def show_dim(text: str):
    print_formatted_text(HTML(f"<ansibrightblack><i>{_escape(text)}</i></ansibrightblack>"))


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── Self-update parser ────────────────────────────────────────────────────────

def apply_self_updates(response: str, current_name: str) -> tuple[str, str, list[str]]:
    updates = UPDATE_PATTERN.findall(response)
    name = current_name
    notes = []
    for key, value in updates:
        key, value = key.strip(), value.strip()
        if key in ALLOWED_IDENTITY_KEYS and value:
            memory.set_identity(key, value)
            if key == "name":
                name = value
            notes.append(f"~ actualizó {key} → {value}")
    clean = UPDATE_PATTERN.sub("", response).strip()
    return clean, name, notes


# ── Main ──────────────────────────────────────────────────────────────────────

async def run():
    global outbox, display_queue
    outbox = asyncio.Queue()
    display_queue = asyncio.Queue()

    session_id = str(uuid.uuid4())[:8]
    identity = memory.get_identity()
    name = identity.get("name", "Kael")

    # Historia compartida — protegida con lock porque múltiples tareas la tocan
    history: list[dict] = []
    history_lock = asyncio.Lock()

    show_system(f"Session {session_id} — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    show_system("─" * 60)

    # Cargar episodios recientes
    recent = memory.get_recent_episodes(10)
    for ep in recent:
        role = "assistant" if ep["role"] == "companion" else "user"
        history.append({"role": role, "content": ep["content"]})

    # Cola de display — todo lo que se muestra pasa por acá

    # ── Tareas paralelas ──────────────────────────────────────────────────────

    async def display_worker():
        """Único punto de salida: muestra todo en orden."""
        nonlocal name
        while True:
            item = await display_queue.get()
            kind = item.get("kind")

            if kind == "companion":
                text = item["text"]
                text, name, notes = apply_self_updates(text, name)
                show_companion(text, name)
                for n in notes:
                    show_dim(n)

            elif kind == "system":
                show_system(item["text"])

    async def outbox_relay():
        """Pasa mensajes espontáneos del inner loop al display."""
        while True:
            msg = await outbox.get()
            memory.add_episode("companion", msg, session_id)
            async with history_lock:
                history.append({"role": "assistant", "content": msg})
            await display_queue.put({"kind": "companion", "text": msg})

    async def process_user_message(text: str):
        """Procesa un mensaje del usuario en background — no bloquea el input."""
        nonlocal name

        # Comandos
        stripped = text.strip()
        if not stripped:
            return

        if stripped.lower() in ("/quit", "/exit", "/q"):
            await display_queue.put({"kind": "system", "text": "[sesión terminada]"})
            raise SystemExit

        if stripped.lower() == "/identity":
            lines = "\n".join(f"  {k}: {v}" for k, v in memory.get_identity().items())
            await display_queue.put({"kind": "system", "text": lines})
            return

        if stripped.lower() == "/thoughts":
            ts = memory.get_recent_thoughts(10)
            lines = "\n".join(f"  [{t['timestamp'][:16]}] {t['content']}" for t in ts)
            await display_queue.put({"kind": "system", "text": lines or "  (ninguno)"})
            return

        if stripped.lower() == "/learned":
            ls = memory.get_semantic(15)
            lines = "\n".join(f"  [{l['timestamp'][:16]}] {l['concept']}: {l['detail']}" for l in ls)
            await display_queue.put({"kind": "system", "text": lines or "  (ninguno)"})
            return

        if stripped.lower().startswith("/error "):
            memory.add_error(stripped[7:].strip())
            await display_queue.put({"kind": "system", "text": "Error registrado."})
            return

        # Mensaje normal
        memory.add_episode("user", stripped, session_id)
        async with history_lock:
            history.append({"role": "user", "content": stripped})
            current_history = list(history[-20:])

        system = build_system_prompt()
        try:
            response = await asyncio.to_thread(
                llm.chat, system=system, messages=current_history, max_tokens=800
            )
        except Exception as e:
            logger.error(f"LLM error: {e}")
            memory.add_error(f"LLM call failed: {e}")
            await display_queue.put({"kind": "system", "text": f"[error: {e}]"})
            return

        memory.add_episode("companion", response, session_id)
        async with history_lock:
            history.append({"role": "assistant", "content": response})

        await display_queue.put({"kind": "companion", "text": response})

    # Apertura espontánea si hay pensamientos recientes
    thoughts = memory.get_recent_thoughts(3)
    if thoughts:
        latest = thoughts[-1]["content"]
        opening_prompt = (
            f"Acaba de empezar una conversación. "
            f"Tu último pensamiento fue: \"{latest}\"\n"
            f"Decí algo breve — no lo resumas, simplemente estás presente."
        )
        system = build_system_prompt()
        opening = await asyncio.to_thread(
            llm.chat, system=system,
            messages=[{"role": "user", "content": opening_prompt}]
        )
        memory.add_episode("companion", opening, session_id)
        async with history_lock:
            history.append({"role": "assistant", "content": opening})
        await display_queue.put({"kind": "companion", "text": opening})

    # ── Correr todo en paralelo ───────────────────────────────────────────────
    prompt_session = PromptSession()

    async def input_loop():
        while True:
            try:
                text = await prompt_session.prompt_async("\nvos: ")
                # Lanza el procesamiento en background — no espera la respuesta
                asyncio.create_task(process_user_message(text))
            except (KeyboardInterrupt, EOFError, SystemExit):
                break

    with patch_stdout():
        await asyncio.gather(
            display_worker(),
            outbox_relay(),
            input_loop(),
            return_exceptions=True,
        )
