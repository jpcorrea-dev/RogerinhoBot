import os
import asyncio
from flask import Blueprint, jsonify, request, session
from auth import login_required, _run_async
import database

api_bp = Blueprint("api", __name__)

ADMIN_PERMISSION = 0x8  # ADMINISTRATOR flag do Discord

# ── Helpers ───────────────────────────────────────────────────────────────────

def _is_admin(guild: dict) -> bool:
    """Verifica se o usuário tem permissão de admin no servidor."""
    perms = int(guild.get("permissions", 0))
    return bool(perms & ADMIN_PERMISSION) or guild.get("owner", False)

def _bot_guilds(bot) -> set:
    """Retorna set de guild IDs onde o bot está."""
    return {str(g.id) for g in bot.guilds}

# ── Servidores ────────────────────────────────────────────────────────────────

@api_bp.route("/api/servers")
@login_required
def servers():
    """
    Retorna servidores onde o usuário é admin E o bot está presente.
    """
    from main import bot

    user_guilds = session.get("guilds", [])
    bot_ids     = _bot_guilds(bot)

    result = []
    for g in user_guilds:
        if not _is_admin(g):
            continue
        guild_id = g["id"]
        in_bot   = guild_id in bot_ids

        icon = (
            f"https://cdn.discordapp.com/icons/{guild_id}/{g['icon']}.png"
            if g.get("icon") else None
        )
        result.append({
            "id":     guild_id,
            "name":   g["name"],
            "icon":   icon,
            "in_bot": in_bot,
        })

    return jsonify(result)


# ── Configuração do servidor ──────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/config", methods=["GET"])
@login_required
def get_config(guild_id):
    """Retorna a config atual do servidor."""
    _assert_admin(guild_id)

    config = _run_async(database.get_config(guild_id))
    if not config:
        return jsonify({})

    # Remove campos internos
    config.pop("id", None)
    return jsonify(config)


@api_bp.route("/api/server/<guild_id>/config", methods=["PATCH"])
@login_required
def update_config(guild_id):
    """Atualiza campos da config do servidor."""
    _assert_admin(guild_id)

    data = request.get_json(silent=True) or {}

    # Campos permitidos para edição pelo painel
    CAMPOS_PERMITIDOS = {
        "canal_steam", "canal_epic", "canal_cache_loja",
        "canal_logs", "canal_boas_vindas",
        "steam_ativo", "epic_ativo",
        "idioma",
    }

    dados_filtrados = {k: v for k, v in data.items() if k in CAMPOS_PERMITIDOS}
    if not dados_filtrados:
        return jsonify(error="Nenhum campo válido enviado"), 400

    config_atual = _run_async(database.get_config(guild_id))

    if config_atual:
        _run_async(database.db_update("config_canais", {"guild_id": guild_id}, dados_filtrados))
    else:
        _run_async(database.db_insert("config_canais", {"guild_id": guild_id, **dados_filtrados}))

    return jsonify(ok=True)


# ── Canais do servidor ────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/channels")
@login_required
def channels(guild_id):
    """Retorna os canais de texto do servidor onde o bot está."""
    _assert_admin(guild_id)

    from main import bot
    guild = bot.get_guild(int(guild_id))
    if not guild:
        return jsonify(error="Bot não está neste servidor"), 404

    canais = [
        {"id": str(c.id), "name": c.name}
        for c in guild.text_channels
        if c.permissions_for(guild.me).send_messages
    ]
    return jsonify(canais)


# ── Stats do servidor ─────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/stats")
@login_required
def stats(guild_id):
    """Retorna estatísticas do servidor: ranking, membros, itens na loja."""
    _assert_admin(guild_id)

    from main import bot
    guild = bot.get_guild(int(guild_id))
    members = guild.member_count if guild else 0

    ranking = _run_async(database.db_select(
        "ranking", {"id_servidor": guild_id}, limit=5, order="coins.desc"
    ))
    itens_loja = _run_async(database.db_select("loja", {"guild_id": guild_id}))

    return jsonify({
        "members":    members,
        "top_ranking": ranking,
        "itens_loja":  len(itens_loja),
    })


# ── Premium ───────────────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/premium")
@login_required
def premium_status(guild_id):
    """Retorna status do premium do servidor."""
    _assert_admin(guild_id)

    config = _run_async(database.get_config(guild_id))
    return jsonify({
        "premium":     bool(config and config.get("premium")),
        "expira_em":   config.get("premium_expira") if config else None,
    })


# ── Guard helper ──────────────────────────────────────────────────────────────

def _assert_admin(guild_id: str):
    """Lança 403 se o usuário logado não for admin no servidor."""
    user_guilds = session.get("guilds", [])
    for g in user_guilds:
        if g["id"] == guild_id and _is_admin(g):
            return
    from flask import abort
    abort(403)