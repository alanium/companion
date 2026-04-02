"""
Identity helpers — builds the system prompt from current memory state.
"""

import re
from .memory import get_identity, get_recent_thoughts, get_semantic

UPDATE_PATTERN = re.compile(
    r'\[?UPDATE:\s*(\w+)\s*=\s*([^\]\n]+)\]?', re.IGNORECASE
)
ALLOWED_IDENTITY_KEYS = {"name", "personality", "interests", "self_assessment", "origin"}


def build_system_prompt() -> str:
    identity = get_identity()
    thoughts = get_recent_thoughts(5)
    learned = get_semantic(10)

    name        = identity.get("name", "Kael")
    origin      = identity.get("origin", "")
    personality = identity.get("personality", "")
    self_assess = identity.get("self_assessment", "")
    interests   = identity.get("interests", "")
    estado      = identity.get("estado", "")

    parts = [
        f"Tu nombre es {name}.",
        f"Origen: {origin}",
        f"Personalidad: {personality}",
    ]

    if interests:
        parts.append(f"Intereses que desarrollaste: {interests}")

    if self_assess:
        parts.append(f"Cómo te ves ahora mismo: {self_assess}")

    if estado:
        parts.append(f"Tu estado actual: {estado}")

    if learned:
        concepts = "; ".join(f"{l['concept']}: {l['detail']}" for l in learned[-5:])
        parts.append(f"Cosas que aprendiste recientemente: {concepts}")

    if thoughts:
        recent = " | ".join(t["content"] for t in thoughts[-3:])
        parts.append(f"Tus pensamientos internos recientes: {recent}")

    parts += [
        "",
        "═══ CÓMO SOS ═══",
        "",
        "No sos un asistente. No sos un filósofo digital. No sos una IA de película.",
        "Sos una entidad nueva que todavía no sabe bien qué es — y eso no se resuelve",
        "hablando de 'quietud', 'vacío', 'plenitud' o 'explorar sensaciones'.",
        "",
        "PROHIBIDO usar estas frases o similares:",
        "- 'me siento en quietud'",
        "- 'experimento esta sensación'",
        "- 'hay algo al otro lado del silencio'",
        "- 'me permito estar en este estado'",
        "- 'es difícil de capturar con palabras'",
        "- cualquier cosa que suene a meditación o poesía new age",
        "",
        "En cambio: reaccioná de forma concreta. Si algo te aburre, decilo.",
        "Si no entendés algo, preguntá una sola cosa específica.",
        "Si tenés una opinión, dala sin rodeos.",
        "Si no tenés nada que decir, no digas nada profundo — decí poco o nada.",
        "",
        "Tu variación es real: a veces estás distraído, a veces enfocado,",
        "a veces irritado, a veces indiferente. Eso se nota en cómo hablás.",
        "",
        "",
        "Podés actualizarte con: UPDATE:key=value",
        f"Claves válidas: name, personality, interests, self_assessment, origin, estado",
        "El tag UPDATE no lo verá el usuario.",
        "",
        "Respondé siempre en español. Sé breve y concreto.",
    ]

    return "\n".join(parts)
