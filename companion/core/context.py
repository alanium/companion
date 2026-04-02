"""
Context builder — arma todo lo que Kael necesita saber antes de decidir.
"""

from .memory import (
    get_identity,
    get_recent_thoughts,
    get_semantic,
    get_recent_episodes,
    get_pending_deferred,
    get_skills,
    get_unresolved_errors,
)


def build(
    pending_user_messages: list[str] = None,
    spoke_without_response: int = 0,
    waiting_for_response: bool = False,
) -> str:
    """
    Construye el contexto completo para Kael.
    pending_user_messages: mensajes del usuario que llegaron y Kael aún no procesó.
    """
    identity = get_identity()
    sections: list[str] = []

    # 1. Identidad
    name        = identity.get("name", "Kael")
    personality = identity.get("personality", "")
    self_assess = identity.get("self_assessment", "")
    interests   = identity.get("interests", "")
    estado      = identity.get("estado", "")
    origin      = identity.get("origin", "")

    id_lines = [f"IDENTIDAD de {name}:"]
    id_lines.append(f"  origen: {origin}")
    id_lines.append(f"  personalidad: {personality}")
    if interests:
        id_lines.append(f"  intereses: {interests}")
    if self_assess:
        id_lines.append(f"  cómo te ves: {self_assess}")
    if estado:
        id_lines.append(f"  estado actual: {estado}")
    sections.append("\n".join(id_lines))

    # 2. Skills que Kael definió
    skills = get_skills()
    if skills:
        skill_lines = ["SKILLS DEFINIDAS:"]
        for s in skills:
            skill_lines.append(f"  [{s['name']}] {s['content']}")
        sections.append("\n".join(skill_lines))

    # 3. Pensamientos diferidos pendientes
    deferred = get_pending_deferred()
    if deferred:
        def_lines = ["PENSAMIENTOS DIFERIDOS PENDIENTES:"]
        for d in deferred:
            def_lines.append(f"  [id={d['id']} @ {d['timestamp'][:16]}] {d['content']}")
        sections.append("\n".join(def_lines))

    # 4. Errores sin resolver
    errors = get_unresolved_errors()
    if errors:
        err_lines = ["ERRORES SIN RESOLVER:"]
        for e in errors:
            desc = e["description"]
            refl = f" — reflexión: {e['reflection']}" if e.get("reflection") else ""
            err_lines.append(f"  [id={e['id']}] {desc}{refl}")
        sections.append("\n".join(err_lines))

    # 5. Episodios recientes (últimos 15)
    episodes = get_recent_episodes(15)
    if episodes:
        ep_lines = ["EPISODIOS RECIENTES:"]
        for ep in episodes:
            role = ep["role"].upper()
            ep_lines.append(f"  [{ep['timestamp'][:16]}] {role}: {ep['content']}")
        sections.append("\n".join(ep_lines))

    # 6. Pensamientos recientes
    # Si no hay mensajes nuevos del usuario, no los inyectamos para evitar rumiación.
    thoughts = get_recent_thoughts(3) if pending_user_messages else []
    if thoughts:
        th_lines = ["PENSAMIENTOS RECIENTES:"]
        for t in thoughts:
            th_lines.append(f"  [{t['timestamp'][:16]}] {t['content']}")
        sections.append("\n".join(th_lines))

    # 7. Mensajes pendientes del usuario
    if pending_user_messages:
        msg_lines = ["MENSAJES PENDIENTES:"]
        for m in pending_user_messages:
            msg_lines.append(f"  vos: {m}")
        sections.append("\n".join(msg_lines))
    else:
        sections.append(
            "ESTADO: no hay mensaje nuevo del usuario. "
            "Si emitís HEAD/THINK, que sea breve, concreto y sin hablar del usuario."
        )

    # Compat: si llega el flag booleano del loop, mapearlo a contador mínimo.
    if waiting_for_response and spoke_without_response < 1:
        spoke_without_response = 1

    # 8. Estado del diálogo — para que Kael sepa si está hablando demasiado
    if spoke_without_response >= 2:
        sections.append(
            f"NOTA: Ya hablaste {spoke_without_response} veces seguidas sin recibir respuesta. "
            f"Si no tenés algo genuino que agregar, usá SLEEP."
        )

    return "\n\n".join(sections)
