import io
import time
import os
import aiohttp
import discord
from discord.ext import tasks
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import database
from economia.premium import verificar_premium

STEAM_KEY           = os.getenv("STEAM_API_KEY", "")
CHECK_INTERVAL_PRO  =  5   # minutos — Rogerinho Pro
CHECK_INTERVAL_FREE = 15   # minutos — plano grátis

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta canvas ─────────────────────────────────────────────────────────────
BG          = ( 15,  12,  28)
CARD        = ( 28,  24,  48)
OURO        = (255, 215,   0)
OURO_ESC    = (160, 120,   0)
OURO_SUA    = (255, 240, 150)
STEAM_AZUL  = (102, 192, 244)
BRANCO      = (255, 255, 255)
CINZA       = ( 90,  80, 130)
W, H        = 860, 220


# ── Fontes ────────────────────────────────────────────────────────────────────

def _fonte(tam):
    for nome in ["Jersey10-Regular.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]:
        p = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, tam)
            except Exception:
                pass
    return ImageFont.load_default()


# ── Download de imagem ────────────────────────────────────────────────────────

async def _baixar(url: str) -> bytes:
    if not url:
        return b""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                return await r.read() if r.status == 200 else b""
    except Exception:
        return b""


# ── Canvas da conquista ───────────────────────────────────────────────────────

async def gerar_canvas_conquista(
    avatar_url: str,
    nome_usuario: str,
    icone_url: str,
    nome_conquista: str,
    descricao: str,
    nome_jogo: str,
) -> io.BytesIO:
    """
    Card horizontal 860×220px:
    [avatar] | [ícone conquista] | [nome conquista / descrição / jogo]
    """
    img  = Image.new("RGBA", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Glow dourado suave à esquerda
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([-60, -60, 320, 300], fill=(*OURO_ESC, 22))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img.paste(glow, (0, 0), glow)

    # Borda ouro
    draw.rectangle([0, 0, W - 1, H - 1], outline=(*OURO_ESC, 80), width=2)

    f_titulo  = _fonte(46)
    f_sub     = _fonte(30)
    f_jogo    = _fonte(24)
    f_label   = _fonte(22)

    # ── Avatar do usuário (esquerda) ──────────────────────────────────────────
    av_raw = await _baixar(avatar_url)
    raio   = 68
    try:
        av = Image.open(io.BytesIO(av_raw)).convert("RGBA").resize((raio*2, raio*2), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (raio*2, raio*2), CARD)

    # Sombra avatar
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    cx_av, cy_av = 84, H // 2
    ImageDraw.Draw(sh).ellipse(
        [cx_av-raio-5, cy_av-raio-4, cx_av+raio+5, cy_av+raio+8], fill=(0,0,0,110))
    sh = sh.filter(ImageFilter.GaussianBlur(8))
    img.paste(sh, (0, 0), sh)

    mask = Image.new("L", (raio*2, raio*2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio*2, raio*2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx_av - raio, cy_av - raio), av)

    # Anel dourado no avatar
    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(anel).ellipse(
        [cx_av-raio-4, cy_av-raio-4, cx_av+raio+4, cy_av+raio+4],
        outline=OURO, width=4)
    img.paste(anel, (0, 0), anel)

    # Nome do usuário abaixo do avatar
    draw.text((cx_av, cy_av + raio + 14), nome_usuario[:14],
              fill=OURO_SUA, font=f_label, anchor="mt")

    # ── Divisor vertical ──────────────────────────────────────────────────────
    draw.line([(168, 20), (168, H - 20)], fill=(*OURO_ESC, 60), width=1)

    # ── Ícone da conquista ────────────────────────────────────────────────────
    ic_raw = await _baixar(icone_url)
    ic_size = 100
    ic_x, ic_y = 188, (H - ic_size) // 2

    try:
        ic = Image.open(io.BytesIO(ic_raw)).convert("RGBA").resize((ic_size, ic_size), Image.LANCZOS)
        # Cantos arredondados no ícone
        mask_ic = Image.new("L", (ic_size, ic_size), 0)
        ImageDraw.Draw(mask_ic).rounded_rectangle([0, 0, ic_size, ic_size], radius=12, fill=255)
        ic.putalpha(mask_ic)
        img.paste(ic, (ic_x, ic_y), ic)
        # Borda suave no ícone
        ic_borda = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(ic_borda).rounded_rectangle(
            [ic_x-2, ic_y-2, ic_x+ic_size+2, ic_y+ic_size+2],
            radius=13, outline=(*OURO_ESC, 120), width=2)
        img.paste(ic_borda, (0, 0), ic_borda)
    except Exception:
        draw.rounded_rectangle([ic_x, ic_y, ic_x+ic_size, ic_y+ic_size],
                                radius=12, fill=CARD)

    # ── Textos (direita do ícone) ─────────────────────────────────────────────
    tx = ic_x + ic_size + 22
    ty = 32

    # Label "🏆 Nova conquista!"
    draw.text((tx, ty), "🏆  Nova conquista desbloqueada!",
              fill=OURO, font=f_label, anchor="lm")

    # Nome da conquista
    nome_corto = nome_conquista[:36]
    draw.text((tx, ty + 38), nome_corto,   fill=BRANCO,    font=f_titulo, anchor="lm")

    # Descrição (truncada)
    desc_corta = (descricao or "")[:60]
    if len(descricao or "") > 60:
        desc_corta += "…"
    draw.text((tx, ty + 96), desc_corta,   fill=CINZA,     font=f_sub,   anchor="lm")

    # Nome do jogo
    draw.text((tx, H - 34), f"🎮  {nome_jogo[:40]}", fill=STEAM_AZUL, font=f_jogo, anchor="lm")

    # Rodapé direito
    draw.text((W - 16, H - 16), "Rogerinho Steam",
              fill=(*OURO_ESC, 160), font=f_label, anchor="rb")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ── Steam API ─────────────────────────────────────────────────────────────────

async def buscar_conquistas_recentes(steam_id: str) -> list:
    if not STEAM_KEY:
        return []
    novas = []
    try:
        async with aiohttp.ClientSession() as session:
            url_jogos = (
                f"https://api.steampowered.com/IPlayerService/GetRecentlyPlayedGames/v1/"
                f"?key={STEAM_KEY}&steamid={steam_id}&count=5"
            )
            async with session.get(url_jogos, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data  = await r.json()
                jogos = data.get("response", {}).get("games", [])

            for jogo in jogos:
                app_id = jogo.get("appid")
                if not app_id:
                    continue
                url_ach = (
                    f"https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"
                    f"?key={STEAM_KEY}&steamid={steam_id}&appid={app_id}&l=portuguese"
                )
                async with session.get(url_ach, timeout=aiohttp.ClientTimeout(total=10)) as r2:
                    if r2.status != 200:
                        continue
                    ach_data = await r2.json()

                ps = ach_data.get("playerstats", {})
                if not ps.get("success"):
                    continue

                nome_jogo  = ps.get("gameName", f"App {app_id}")
                for ach in ps.get("achievements", []):
                    if ach.get("achieved") != 1:
                        continue
                    unlock_time = int(ach.get("unlocktime", 0))
                    if unlock_time == 0:
                        continue
                    novas.append({
                        "app_id":      app_id,
                        "nome_jogo":   nome_jogo,
                        "apiname":     ach.get("apiname", ""),
                        "nome":        ach.get("name", "Conquista"),
                        "descricao":   ach.get("description", ""),
                        "unlock_time": unlock_time,
                    })
    except Exception as e:
        print(f"[STEAM CONQUISTAS] Erro buscar {steam_id}: {e}")
    return novas


async def buscar_icone_conquista(app_id: int, apiname: str) -> str:
    if not STEAM_KEY:
        return ""
    try:
        async with aiohttp.ClientSession() as s:
            url = (
                f"https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/"
                f"?key={STEAM_KEY}&appid={app_id}&l=portuguese"
            )
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                data = await r.json()
                for a in (data.get("game", {})
                              .get("availableGameStats", {})
                              .get("achievements", [])):
                    if a.get("name") == apiname:
                        return a.get("icon", "")
    except Exception:
        pass
    return ""


# ── Task principal ────────────────────────────────────────────────────────────

def registrar_task(bot):

    @tasks.loop(minutes=CHECK_INTERVAL_PRO)   # roda a cada 5 min; filtra grátis internamente
    async def monitorar_conquistas():
        if not STEAM_KEY:
            return

        try:
            perfis = await database.db_select("steam_perfis")
        except Exception as e:
            print(f"[STEAM CONQUISTAS] Erro ao buscar perfis: {e}")
            return

        agora_min = int(time.time()) // 60

        for row in perfis:
            user_id            = row.get("user_id")
            guild_id           = row.get("guild_id")
            steam_id           = row.get("steam_id")
            ultima_verificacao = int(row.get("ultima_verificacao") or 0)
            ultima_conquista   = row.get("ultima_conquista_id") or ""

            if not steam_id or not guild_id:
                continue

            # Pro: verifica a cada 5 min. Grátis: só nos ciclos múltiplos de 15 min
            is_pro = await verificar_premium(guild_id)
            if not is_pro and (agora_min % CHECK_INTERVAL_FREE != 0):
                continue

            # ── Busca somente o servidor onde a conta foi conectada ───────────
            guild  = bot.get_guild(int(guild_id))
            if not guild:
                continue

            cfg      = await database.get_config(guild_id)
            canal_id = cfg.get("canal_conquistas_steam") if cfg else None
            if not canal_id:
                continue

            canal = bot.get_channel(int(canal_id))
            if not canal:
                continue

            membro = guild.get_member(int(user_id))
            if not membro:
                continue

            # ── Busca conquistas ──────────────────────────────────────────────
            try:
                conquistas = await buscar_conquistas_recentes(steam_id)
            except Exception as e:
                print(f"[STEAM CONQUISTAS] Erro {steam_id}: {e}")
                continue

            conquistas.sort(key=lambda x: x["unlock_time"])

            novas = [
                c for c in conquistas
                if c["unlock_time"] > ultima_verificacao
                and c["apiname"] != ultima_conquista
            ]

            if not novas:
                continue

            # Atualiza registro
            ultima_nova = novas[-1]
            await database.db_update(
                "steam_perfis",
                {"user_id": user_id, "guild_id": guild_id},
                {
                    "ultima_conquista_id": ultima_nova["apiname"],
                    "ultima_verificacao":  int(time.time()),
                }
            )

            # Posta (máx 3 por ciclo)
            for conquista in novas[:3]:
                try:
                    icone_url = await buscar_icone_conquista(
                        conquista["app_id"], conquista["apiname"]
                    )

                    buf = await gerar_canvas_conquista(
                        avatar_url    = membro.display_avatar.with_size(256).url,
                        nome_usuario  = membro.display_name,
                        icone_url     = icone_url,
                        nome_conquista= conquista["nome"],
                        descricao     = conquista["descricao"],
                        nome_jogo     = conquista["nome_jogo"],
                    )

                    arquivo = discord.File(fp=buf, filename="conquista.png")
                    await canal.send(
                        content=membro.mention,
                        file=arquivo
                    )

                except discord.Forbidden:
                    print(f"[STEAM CONQUISTAS] Sem permissão canal {canal_id}")
                except Exception as e:
                    print(f"[STEAM CONQUISTAS] Erro ao postar: {e}")

    bot.monitorar_conquistas = monitorar_conquistas
