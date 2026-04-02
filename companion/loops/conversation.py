"""
Conversation loop — the CLI interface to talk with the companion.
"""

import re
import uuid
import logging
from datetime import datetime

from companion.core import memory, llm
from companion.core.identity import build_system_prompt

try:
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.prompt import Prompt
    from rich.rule import Rule
    _rich = True
    console = Console()
except ImportError:
    _rich = False

logger = logging.getLogger("conversation")

ALLOWED_IDENTITY_KEYS = {"name", "personality", "interests", "self_assessment", "origin"}
UPDATE_PATTERN = re.compile(r'\[UPDATE:(\w+)=([^\]]+)\]')


def _apply_self_updates(response: str, current_name: str) -> tuple[str, str]:
    """
    Finds [UPDATE:key=value] tags in the response.
    Applies valid ones to identity, strips all tags from visible text.
    Returns (clean_text, updated_name).
    """
    updates = UPDATE_PATTERN.findall(response)
    name = current_name

    for key, value in updates:
        key = key.strip()
        value = value.strip()
        if key in ALLOWED_IDENTITY_KEYS and value:
            memory.set_identity(key, value)
            if key == "name":
                name = value
            if _rich:
                console.print(f"[dim italic]~ {current_name} actualizó {key} → {value}[/dim italic]")
            else:
                print(f"[~ actualizó {key} → {value}]")

    clean = UPDATE_PATTERN.sub("", response).strip()
    return clean, name


def _print_companion(text: str, name: str):
    if _rich:
        console.print(f"\n[bold cyan]{name}[/bold cyan]")
        console.print(Markdown(text))
    else:
        print(f"\n{name}: {text}\n")


def _print_system(text: str):
    if _rich:
        console.print(f"[dim]{text}[/dim]")
    else:
        print(f"[{text}]")


def _get_input(prompt_text: str) -> str:
    if _rich:
        return Prompt.ask(f"\n[bold yellow]{prompt_text}[/bold yellow]")
    else:
        return input(f"\n{prompt_text}: ")


def run():
    session_id = str(uuid.uuid4())[:8]
    identity = memory.get_identity()
    name = identity.get("name", "Kael")

    _print_system(f"Session {session_id} — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    if _rich:
        console.print(Rule(style="dim"))

    history: list[dict] = []

    # Seed with recent episodes for continuity
    recent = memory.get_recent_episodes(10)
    for ep in recent:
        role = "assistant" if ep["role"] == "companion" else "user"
        history.append({"role": role, "content": ep["content"]})

    # Opening if there are recent thoughts
    thoughts = memory.get_recent_thoughts(3)
    if thoughts:
        latest = thoughts[-1]["content"]
        opening_prompt = (
            f"Acaba de comenzar una conversación. "
            f"Tu último pensamiento fue: \"{latest}\"\n"
            f"Decí algo breve para abrir — no lo resumas, simplemente estás presente."
        )
        system = build_system_prompt()
        opening = llm.chat(system=system, messages=[{"role": "user", "content": opening_prompt}])
        opening, name = _apply_self_updates(opening, name)
        _print_companion(opening, name)
        memory.add_episode("companion", opening, session_id)
        history.append({"role": "assistant", "content": opening})

    # Main loop
    while True:
        try:
            user_input = _get_input("vos")
        except (EOFError, KeyboardInterrupt):
            _print_system("\n[sesión terminada]")
            break

        stripped = user_input.strip()
        if not stripped:
            continue

        # Commands
        if stripped.lower() in ("/quit", "/exit", "/q"):
            _print_system("[sesión terminada]")
            break

        if stripped.lower() == "/identity":
            id_data = memory.get_identity()
            if _rich:
                from rich.table import Table
                t = Table(show_header=False, box=None)
                for k, v in id_data.items():
                    t.add_row(f"[dim]{k}[/dim]", v)
                console.print(t)
            else:
                for k, v in id_data.items():
                    print(f"  {k}: {v}")
            continue

        if stripped.lower() == "/thoughts":
            ts = memory.get_recent_thoughts(10)
            for t in ts:
                print(f"  [{t['timestamp'][:16]}] {t['content']}")
            continue

        if stripped.lower() == "/learned":
            ls = memory.get_semantic(15)
            for l in ls:
                print(f"  [{l['timestamp'][:16]}] {l['concept']}: {l['detail']}")
            continue

        if stripped.lower().startswith("/error "):
            desc = stripped[7:].strip()
            memory.add_error(desc)
            _print_system(f"Error registrado: {desc}")
            continue

        # Store user message
        memory.add_episode("user", stripped, session_id)
        history.append({"role": "user", "content": stripped})

        # Get response
        system = build_system_prompt()
        try:
            response = llm.chat(
                system=system,
                messages=history[-20:],
                max_tokens=800,
            )
        except Exception as e:
            logger.error(f"LLM error: {e}")
            _print_system(f"[error: {e}]")
            memory.add_error(f"LLM call failed: {e}")
            continue

        # Apply any self-updates the companion emitted
        response, name = _apply_self_updates(response, name)

        # Store and display
        memory.add_episode("companion", response, session_id)
        history.append({"role": "assistant", "content": response})
        _print_companion(response, name)
