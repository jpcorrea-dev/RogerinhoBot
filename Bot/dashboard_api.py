import os
import requests as req
from flask import Blueprint, jsonify, request, session, abort
from auth import login_required
import database

api_bp = Blueprint("api", __name__)

ADMIN_PERMISSION = 0x8

# ── Helpers ───────────────────────────────────────────────────────────────────

def _is_admin(guild: dict) -> bool:
    perms = int(guild.get("permissions", 0))
    return bool(perms & ADMIN_PERMISSION) or guild.get("owner", False)

def _bot_guilds(bot) -> set:
    return {str(g.id) for g in bot.guilds}

def _assert_admin(guild_id: str):
    user_guilds = session.get("guilds", [])
    for g in user_guilds:
        if g["id"] == guild_id and _is_admin(g):
            return
    abort(403)

def _run(coro):
    """Roda coroutine asyncio de dentro do Flask (thread síncrona)."""
    import asyncio, concurrent.futures
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, coro).result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)

# ── Servidores ────────────────────────────────────────────────────────────────

@api_bp.route("/api/servers")
@login_required
def servers():
    from main import bot
    user_guilds = session.get("guilds", [])
    bot_ids     = _bot_guilds(bot)

    result = []
    for g in user_guilds:
        if not _is_admin(g):
            continue
        guild_id = g["id"]
        icon = (
            f"https://cdn.discordapp.com/icons/{guild_id}/{g['icon']}.png"
            if g.get("icon") else None
        )
        result.append({
            "id":     guild_id,
            "name":   g["name"],
            "icon":   icon,
            "in_bot": guild_id in bot_ids,
        })
    return jsonify(result)

# ── Config ────────────────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/config", methods=["GET"])
@login_required
def get_config(guild_id):
    _assert_admin(guild_id)
    config = _run(database.get_config(guild_id))
    if not config:
        return jsonify({})
    config.pop("id", None)
    return jsonify(config)


@api_bp.route("/api/server/<guild_id>/config", methods=["PATCH"])
@login_required
def update_config(guild_id):
    _assert_admin(guild_id)
    data = request.get_json(silent=True) or {}

    CAMPOS = {
        "canal_steam", "canal_epic", "canal_cache_loja",
        "canal_logs", "canal_boas_vindas",
        "steam_ativo", "epic_ativo", "idioma",
    }
    dados = {k: v for k, v in data.items() if k in CAMPOS}
    if not dados:
        return jsonify(error="Nenhum campo válido"), 400

    config_atual = _run(database.get_config(guild_id))
    if config_atual:
        _run(database.db_update("config_canais", {"guild_id": guild_id}, dados))
    else:
        _run(database.db_insert("config_canais", {"guild_id": guild_id, **dados}))

    return jsonify(ok=True)

# ── Canais ────────────────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/channels")
@login_required
def channels(guild_id):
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

# ── Stats ─────────────────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/stats")
@login_required
def stats(guild_id):
    _assert_admin(guild_id)
    from main import bot
    guild   = bot.get_guild(int(guild_id))
    members = guild.member_count if guild else 0

    ranking    = _run(database.db_select("ranking",    {"id_servidor": guild_id})) or []
    itens_loja = _run(database.db_select("loja",       {"guild_id":    guild_id})) or []

    return jsonify({
        "members":     members,
        "top_ranking": ranking[:5],
        "itens_loja":  len(itens_loja),
    })

# ── Premium ───────────────────────────────────────────────────────────────────

@api_bp.route("/api/server/<guild_id>/premium")
@login_required
def premium_status(guild_id):
    _assert_admin(guild_id)
    config = _run(database.get_config(guild_id))
    return jsonify({
        "premium":   bool(config and config.get("premium")),
        "expira_em": config.get("premium_expira") if config else None,
    })