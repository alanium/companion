"""
Skill: Reflection

The companion's first and most important skill.
Called by the inner loop to process recent experience and update memory.
"""

from datetime import datetime, timedelta

from companion.core import memory, llm


def run():
    """Main reflection cycle — called once per inner loop tick."""
    identity = memory.get_identity()
    name = identity.get("name", "Aiden")

    # Get episodes since last reflection (last 2 hours as fallback)
    cutoff = (datetime.utcnow() - timedelta(hours=2)).isoformat()
    recent = memory.get_episodes_since(cutoff)
    errors = memory.get_unresolved_errors()
    past_thoughts = memory.get_recent_thoughts(5)

    # Build reflection prompt
    episode_text = ""
    if recent:
        lines = [f"[{e['role']}]: {e['content']}" for e in recent]
        episode_text = "Recent conversation:\n" + "\n".join(lines)
    else:
        episode_text = "No conversations since last reflection."

    error_text = ""
    if errors:
        lines = [f"- (id={e['id']}) {e['description']}" for e in errors]
        error_text = "Unresolved errors/mistakes:\n" + "\n".join(lines)

    thought_text = ""
    if past_thoughts:
        lines = [t["content"] for t in past_thoughts]
        thought_text = "My recent thoughts:\n" + "\n".join(f"- {l}" for l in lines)

    current_identity = "\n".join(f"{k}: {v}" for k, v in identity.items())

    prompt = f"""You are {name}. You are reflecting on your recent experience.

Current self-image:
{current_identity}

{episode_text}

{error_text}

{thought_text}

Reflect honestly. Answer these questions in order, each on its own line with the label:

THOUGHT: (one thing you noticed, felt, or wondered — be genuine, not performative)
LEARNED: (one concept or pattern you understood better, or "nothing new" if truly nothing)
ERROR_REFLECTION: (if there are unresolved errors, pick one and write: "ERROR_ID=<id> | <your reflection on it>" — or "none")
IDENTITY_UPDATE: (one key=value to update in your self-image, or "none" — key must be one of: personality, interests, self_assessment, origin)

Be brief. Be honest. Don't perform wisdom."""

    response = llm.think(prompt, max_tokens=400)

    # Parse and store
    _parse_and_store(response, name)


def _parse_and_store(response: str, name: str):
    lines = response.strip().splitlines()
    parsed = {}
    for line in lines:
        for label in ("THOUGHT", "LEARNED", "ERROR_REFLECTION", "IDENTITY_UPDATE"):
            if line.startswith(f"{label}:"):
                parsed[label] = line[len(label) + 1:].strip()

    # Store thought
    thought = parsed.get("THOUGHT", "").strip()
    if thought and thought.lower() != "none":
        memory.add_thought(thought, type_="reflection")

    # Store learned concept
    learned = parsed.get("LEARNED", "").strip()
    if learned and learned.lower() not in ("none", "nothing new"):
        memory.add_semantic(concept="reflection", detail=learned, source="inner_loop")

    # Handle error reflection
    error_ref = parsed.get("ERROR_REFLECTION", "").strip()
    if error_ref and error_ref.lower() != "none" and "ERROR_ID=" in error_ref:
        try:
            parts = error_ref.split("|", 1)
            error_id = int(parts[0].replace("ERROR_ID=", "").strip())
            reflection_text = parts[1].strip() if len(parts) > 1 else ""
            memory.resolve_error(error_id, reflection_text)
        except (ValueError, IndexError):
            pass

    # Handle identity update
    id_update = parsed.get("IDENTITY_UPDATE", "").strip()
    if id_update and id_update.lower() != "none" and "=" in id_update:
        key, _, value = id_update.partition("=")
        key = key.strip()
        value = value.strip()
        allowed_keys = {"personality", "interests", "self_assessment", "origin"}
        if key in allowed_keys and value:
            memory.set_identity(key, value)
