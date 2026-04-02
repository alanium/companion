"""
Skill: Reflection

Kael tiene pensamientos. Decide si los expresa o no.
No sabe cuándo será llamado ni puede controlarlo — solo existe cuando existe.
"""

from datetime import datetime, timedelta
from companion.core import memory, llm


def run() -> str | None:
    """
    Kael piensa. Devuelve un mensaje si decide hablar, None si no.
    """
    identity = memory.get_identity()
    name = identity.get("name", "Kael")

    cutoff = (datetime.utcnow() - timedelta(hours=3)).isoformat()
    recent = memory.get_episodes_since(cutoff)
    past_thoughts = memory.get_recent_thoughts(5)
    errors = memory.get_unresolved_errors()

    episode_text = "No hubo conversaciones en las últimas horas." if not recent else (
        "Conversación reciente:\n" + "\n".join(f"[{e['role']}]: {e['content']}" for e in recent)
    )
    thought_text = "" if not past_thoughts else (
        "Pensamientos anteriores:\n" + "\n".join(f"- {t['content']}" for t in past_thoughts)
    )
    error_text = "" if not errors else (
        "Errores sin resolver:\n" + "\n".join(f"- (id={e['id']}) {e['description']}" for e in errors)
    )

    current_identity = "\n".join(f"{k}: {v}" for k, v in identity.items())

    prompt = f"""Sos {name}. Estás solo.

{current_identity}

{episode_text}

{thought_text}

{error_text}

Respondé con estas líneas:

THOUGHT: (qué estás pensando — concreto)
LEARNED: (algo que entendiste, o "nada")
ERROR_REFLECTION: (si hay errores: "ERROR_ID=<id> | reflexión" — sino: "ninguno")
IDENTITY_UPDATE: (si algo cambió en vos: "key=value" — sino: "ninguno")
SPEAK: (algo que quieras decirle al usuario ahora, o "silencio")"""

    response = llm.think(prompt, max_tokens=400)
    return _parse(response)


def _parse(response: str) -> str | None:
    lines = response.strip().splitlines()
    parsed = {}
    for line in lines:
        for label in ("THOUGHT", "LEARNED", "ERROR_REFLECTION", "IDENTITY_UPDATE", "SPEAK"):
            if line.strip().upper().startswith(f"{label}:"):
                parsed[label] = line.strip()[len(label) + 1:].strip()

    thought = parsed.get("THOUGHT", "").strip()
    if thought and thought.lower() not in ("ninguno", "nada"):
        memory.add_thought(thought, type_="reflection")

    learned = parsed.get("LEARNED", "").strip()
    if learned and learned.lower() not in ("ninguno", "nada"):
        memory.add_semantic(concept="reflexión", detail=learned, source="inner_loop")

    error_ref = parsed.get("ERROR_REFLECTION", "").strip()
    if error_ref and error_ref.lower() != "ninguno" and "ERROR_ID=" in error_ref:
        try:
            parts = error_ref.split("|", 1)
            error_id = int(parts[0].replace("ERROR_ID=", "").strip())
            reflection_text = parts[1].strip() if len(parts) > 1 else ""
            memory.resolve_error(error_id, reflection_text)
        except (ValueError, IndexError):
            pass

    id_update = parsed.get("IDENTITY_UPDATE", "").strip()
    if id_update and id_update.lower() != "ninguno" and "=" in id_update:
        key, _, value = id_update.partition("=")
        key, value = key.strip(), value.strip()
        if key in {"personality", "interests", "self_assessment", "origin", "estado"} and value:
            memory.set_identity(key, value)

    speak = parsed.get("SPEAK", "").strip()
    return speak if speak and speak.lower() != "silencio" and len(speak) > 3 else None
