"""
Entry point.
python -m companion.main
python -m companion.main --verbose
"""

import argparse
import asyncio
import logging

logging.basicConfig(level=logging.WARNING)


async def _main():
    from companion.core.memory import init_db, seed_identity
    init_db()
    seed_identity()

    import uuid
    from prompt_toolkit import PromptSession
    from prompt_toolkit import print_formatted_text
    from prompt_toolkit.formatted_text import HTML
    from prompt_toolkit.patch_stdout import patch_stdout
    from companion.agent import run as run_agent
    from companion.core.memory import get_identity

    user_queue: asyncio.Queue = asyncio.Queue()
    speak_queue: asyncio.Queue = asyncio.Queue()

    identity = get_identity()
    name = identity.get("name", "Kael")

    def show(text: str, sender: str = "kael"):
        from datetime import datetime
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if sender == "kael":
            channel = "voice"
            if isinstance(text, dict):
                channel = text.get("channel", "voice")
                text = text.get("text", "")

            # Check for self-updates in speak content
            import re
            UPDATE_PATTERN = re.compile(r'\[?UPDATE:\s*(\w+)\s*=\s*([^\]\n]+)\]?', re.IGNORECASE)
            updates = UPDATE_PATTERN.findall(text)
            for key, value in updates:
                allowed = {"name", "personality", "interests", "self_assessment", "origin", "estado"}
                if key.strip() in allowed:
                    from companion.core.memory import set_identity
                    set_identity(key.strip(), value.strip())
                    if key.strip() == "name":
                        nonlocal name
                        name = value.strip()
            clean = UPDATE_PATTERN.sub("", text).strip()

            n = get_identity().get("name", "Kael")

            if channel == "head":
                print_formatted_text(HTML(f"\n<b><ansimagenta>{n} [cabeza]</ansimagenta></b> <ansibrightblack>{ts}</ansibrightblack>"))
            elif channel == "thought":
                print_formatted_text(HTML(f"\n<b><ansiyellow>{n} [pensamiento]</ansiyellow></b> <ansibrightblack>{ts}</ansibrightblack>"))
            else:
                print_formatted_text(HTML(f"\n<b><ansicyan>{n} [voz]</ansicyan></b> <ansibrightblack>{ts}</ansibrightblack>"))

            safe = clean.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if channel == "thought":
                print_formatted_text(HTML(f"<ansibrightblack><i>{safe}</i></ansibrightblack>\n"))
            else:
                print_formatted_text(HTML(f"{safe}\n"))
        else:
            safe = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            print_formatted_text(HTML(f"<ansibrightblack>[{ts}] {safe}</ansibrightblack>"))

    async def display_loop():
        while True:
            msg = await speak_queue.get()
            show(msg, "kael")

    async def input_loop():
        session = PromptSession()
        show(f"— session {str(uuid.uuid4())[:8]} —", "system")
        while True:
            try:
                text = await session.prompt_async("\nvos: ")
                stripped = text.strip()
                if not stripped:
                    continue
                if stripped.lower() in ("/q", "/quit", "/exit"):
                    show("[sesión terminada]", "system")
                    break
                if stripped.lower() == "/identity":
                    from companion.core.memory import get_identity
                    for k, v in get_identity().items():
                        show(f"  {k}: {v}", "system")
                    continue
                if stripped.lower() == "/thoughts":
                    from companion.core.memory import get_recent_thoughts
                    for t in get_recent_thoughts(10):
                        show(f"  [{t['timestamp'][:16]}] {t['content']}", "system")
                    continue
                if stripped.lower() == "/skills":
                    from companion.core.memory import get_skills
                    for s in get_skills():
                        show(f"  {s['name']}: {s['content']}", "system")
                    continue
                await user_queue.put(stripped)
            except (KeyboardInterrupt, EOFError):
                break

    agent_task = asyncio.create_task(run_agent(user_queue, speak_queue))
    display_task = asyncio.create_task(display_loop())

    with patch_stdout():
        await input_loop()

    agent_task.cancel()
    display_task.cancel()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    asyncio.run(_main())


if __name__ == "__main__":
    main()
