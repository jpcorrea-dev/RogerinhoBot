import os
import secrets
import requests
from functools import wraps
from flask import Blueprint, redirect, request, jsonify, session

auth_bp = Blueprint("auth", __name__)

DISCORD_CLIENT_ID     = os.getenv("DISCORD_CLIENT_ID")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
DISCORD_REDIRECT_URI  = "https://rogerinho-bot.discloud.app/auth/callback"
DISCORD_API           = "https://discord.com/api/v10"
FRONTEND_URL          = "https://rogerinho-bot.vercel.app"

# ── Helpers ───────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user" not in session:
            return jsonify(error="Não autenticado"), 401
        return f(*args, **kwargs)
    return decorated

# ── Rotas ─────────────────────────────────────────────────────────────────────

@auth_bp.route("/auth/login")
def login():
    state = secrets.token_urlsafe(16)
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
    code = request.args.get("code")
    if not code:
        return redirect(f"{FRONTEND_URL}/dashboard.html?error=sem_codigo")

    # Troca code por access_token — síncrono, sem asyncio
    resp = requests.post(f"{DISCORD_API}/oauth2/token", data={
        "client_id":     DISCORD_CLIENT_ID,
        "client_secret": DISCORD_CLIENT_SECRET,
        "grant_type":    "authorization_code",
        "code":          code,
        "redirect_uri":  DISCORD_REDIRECT_URI,
    })

    if resp.status_code != 200:
        print(f"[AUTH] Erro token: {resp.status_code} {resp.text}", flush=True)
        return redirect(f"{FRONTEND_URL}/dashboard.html?error=falha_token")

    access_token = resp.json().get("access_token")
    if not access_token:
        return redirect(f"{FRONTEND_URL}/dashboard.html?error=falha_token")

    headers = {"Authorization": f"Bearer {access_token}"}

    # Busca dados do usuário
    user_resp = requests.get(f"{DISCORD_API}/users/@me", headers=headers)
    if user_resp.status_code != 200:
        return redirect(f"{FRONTEND_URL}/dashboard.html?error=falha_usuario")
    user = user_resp.json()

    # Busca servidores do usuário
    guilds_resp = requests.get(f"{DISCORD_API}/users/@me/guilds", headers=headers)
    guilds = guilds_resp.json() if guilds_resp.status_code == 200 else []

    session["user"] = {
        "id":            user["id"],
        "username":      user["username"],
        "discriminator": user.get("discriminator", "0"),
        "avatar":        user.get("avatar"),
        "global_name":   user.get("global_name") or user["username"],
    }
    session["guilds"] = guilds
    session.permanent = True

    print(f"[AUTH] Login OK: {user['username']}", flush=True)
    return redirect(f"{FRONTEND_URL}/dashboard.html")


@auth_bp.route("/auth/logout")
def logout():
    session.clear()
    return redirect(FRONTEND_URL)


@auth_bp.route("/auth/me")
@login_required
def me():
    user   = session["user"]
    avatar = (
        f"https://cdn.discordapp.com/avatars/{user['id']}/{user['avatar']}.png"
        if user.get("avatar")
        else f"https://cdn.discordapp.com/embed/avatars/{int(user['id']) % 5}.png"
    )
    return jsonify({**user, "avatar_url": avatar})