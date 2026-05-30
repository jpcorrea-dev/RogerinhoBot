import os
import secrets
import aiohttp
import asyncio
from functools import wraps
from flask import Blueprint, redirect, request, jsonify, session

auth_bp = Blueprint("auth", __name__)

DISCORD_CLIENT_ID     = os.getenv("DISCORD_CLIENT_ID")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
DISCORD_REDIRECT_URI  = "https://rogerinho-bot.discloud.app/auth/callback"
DISCORD_API           = "https://discord.com/api/v10"

FRONTEND_URL          = "https://rogerinho-bot.vercel.app"   # ajuste para seu domínio Vercel

# ── Helpers ───────────────────────────────────────────────────────────────────

def login_required(f):
    """Decorator que exige sessão válida."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user" not in session:
            return jsonify(error="Não autenticado"), 401
        return f(*args, **kwargs)
    return decorated

def _run_async(coro):
    """Roda coroutine asyncio dentro do contexto Flask (thread síncrona)."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(asyncio.run, coro)
                return future.result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)

# ── Rotas ─────────────────────────────────────────────────────────────────────

@auth_bp.route("/auth/login")
def login():
    """Redireciona o usuário para o OAuth2 do Discord."""
    state = secrets.token_urlsafe(16)
    session["oauth_state"] = state

    params = (
        f"client_id={DISCORD_CLIENT_ID}"
        f"&redirect_uri={DISCORD_REDIRECT_URI}"
        f"&response_type=code"
        f"&scope=identify+guilds"
        f"&state={state}"
        f"&prompt=none"
    )
    return redirect(f"https://discord.com/oauth2/authorize?{params}")


@auth_bp.route("/auth/callback")
def callback():
    """Recebe o code do Discord, troca pelo token e salva a sessão."""
    code  = request.args.get("code")
    state = request.args.get("state")

    if not code:
        return redirect(f"{FRONTEND_URL}/dashboard?error=sem_codigo")

    if state != session.pop("oauth_state", None):
        return redirect(f"{FRONTEND_URL}/dashboard?error=estado_invalido")

    async def _trocar_token():
        async with aiohttp.ClientSession() as s:
            # Troca code por access_token
            async with s.post(f"{DISCORD_API}/oauth2/token", data={
                "client_id":     DISCORD_CLIENT_ID,
                "client_secret": DISCORD_CLIENT_SECRET,
                "grant_type":    "authorization_code",
                "code":          code,
                "redirect_uri":  DISCORD_REDIRECT_URI,
            }) as resp:
                if resp.status != 200:
                    return None, None
                token_data = await resp.json()

            access_token = token_data.get("access_token")
            if not access_token:
                return None, None

            headers = {"Authorization": f"Bearer {access_token}"}

            # Busca dados do usuário
            async with s.get(f"{DISCORD_API}/users/@me", headers=headers) as resp:
                user = await resp.json() if resp.status == 200 else None

            # Busca servidores do usuário
            async with s.get(f"{DISCORD_API}/users/@me/guilds", headers=headers) as resp:
                guilds = await resp.json() if resp.status == 200 else []

            return user, guilds

    user, guilds = _run_async(_trocar_token())

    if not user:
        return redirect(f"{FRONTEND_URL}/dashboard?error=falha_token")

    # Salva na sessão Flask
    session["user"]   = {
        "id":            user["id"],
        "username":      user["username"],
        "discriminator": user.get("discriminator", "0"),
        "avatar":        user.get("avatar"),
        "global_name":   user.get("global_name") or user["username"],
    }
    session["guilds"] = guilds
    session.permanent = True

    return redirect(f"{FRONTEND_URL}/dashboard")


@auth_bp.route("/auth/logout")
def logout():
    session.clear()
    return redirect(FRONTEND_URL)


@auth_bp.route("/auth/me")
@login_required
def me():
    """Retorna os dados do usuário logado."""
    user   = session["user"]
    avatar = (
        f"https://cdn.discordapp.com/avatars/{user['id']}/{user['avatar']}.png"
        if user.get("avatar")
        else f"https://cdn.discordapp.com/embed/avatars/{int(user['id']) % 5}.png"
    )
    return jsonify({**user, "avatar_url": avatar})