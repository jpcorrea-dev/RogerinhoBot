import io
import re
import os
import time
import aiohttp
import discord
from discord import app_commands
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import database

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEAM_KEY = os.getenv("STEAM_API_KEY", "")

# ── Paleta ────────────────────────────────────────────────────────────────────
BG           = ( 12,  10,  22)
CARD         = ( 26,  22,  50)
OURO         = (255, 215,   0)
OURO_ESCURO  = (160, 120,   0)
OURO_SUAVE   = (255, 240, 150)
STEAM_AZUL   = (102, 192, 244)
BRANCO       = (255, 255, 255)
CINZA        = ( 90,  80, 130)
VERDE        = ( 90, 220, 100)
W, H         = 1000, 520


# ── Fontes ────────────────────────────────────────────────────────────────────

def _fonte(tam, bold=False):
    prefs = (["DejaVuSans-Bold.ttf", "Jersey10-Regular.ttf"] if bold
             else ["Jersey10-Regular.ttf", "DejaVuSans.ttf"])
    for nome in prefs:
        p = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, tam)
            except Exception:
                pass
    return ImageFont.load_default()


# ── Steam API ─────────────────────────────────────────────────────────────────

async def resolver_steamid(url_ou_id: str) -> str | None:
    """Converte URL de perfil Steam ou vanity name para SteamID64."""
    txt = url_ou_id.strip().rstrip("/")

    # Já é um SteamID64 numérico
    if re.fullmatch(r"\d{17}", txt):
        return txt

    # Extrai vanity name ou ID64 da URL
    m = re.search(r"steamcommunity\.com/(id|profiles)/([^/?#]+)", txt)
    if not m:
        return None

    tipo, valor = m.group(1), m.group(2)

    if tipo == "profiles" and re.fullmatch(r"\d{17}", valor):
        return valor

    # Vanity URL → resolve via API
    async with aiohttp.ClientSession() as s:
        url = (f"https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/"
               f"?key={STEAM_KEY}&vanityurl={valor}")
        async with s.get(url) as r:
            data = await r.json()
            resp = data.get("response", {})
            if resp.get("success") == 1:
                return resp["steamid"]
    return None


async def buscar_perfil(steam_id: str) -> dict:
    async with aiohttp.ClientSession() as s:
        url = (f"https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/"
               f"?key={STEAM_KEY}&steamids={steam_id}")
        async with s.get(url) as r:
            data = await r.json()
            players = data.get("response", {}).get("players", [])
            return players[0] if players else {}


async def buscar_jogos_recentes(steam_id: str) -> list:
    async with aiohttp.ClientSession() as s:
        url = (f"https://api.steampowered.com/IPlayerService/GetRecentlyPlayedGames/v1/"
               f"?key={STEAM_KEY}&steamid={steam_id}&count=3")
        async with s.get(url) as r:
            data = await r.json()
            return data.get("response", {}).get("games", [])


async def buscar_nivel(steam_id: str) -> int:
    async with aiohttp.ClientSession() as s:
        url = (f"https://api.steampowered.com/IPlayerService/GetSteamLevel/v1/"
               f"?key={STEAM_KEY}&steamid={steam_id}")
        async with s.get(url) as r:
            data = await r.json()
            return data.get("response", {}).get("player_level", 0)


async def _baixar_imagem(url: str) -> bytes:
    if not url:
        return b""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                return await r.read() if r.status == 200 else b""
    except Exception:
        return b""


# ── Canvas ────────────────────────────────────────────────────────────────────

def _sombra(draw, xy, txt, font, fill, anchor="lm"):
    x, y = xy
    draw.text((x+2, y+2), txt, fill=(0,0,0,200), font=font, anchor=anchor)
    draw.text((x, y),     txt, fill=fill,         font=font, anchor=anchor)


def _circulo_img(img, raw: bytes, cx, cy, raio, cor_anel):
    t = raio * 2
    try:
        av = Image.open(io.BytesIO(raw)).convert("RGBA").resize((t, t), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (t, t), CARD)
    sh = Image.new("RGBA", img.size, (0,0,0,0))
    ImageDraw.Draw(sh).ellipse(
        [cx-raio-6, cy-raio-4, cx+raio+6, cy+raio+10], fill=(0,0,0,120))
    sh = sh.filter(ImageFilter.GaussianBlur(8))
    img.paste(sh, (0,0), sh)
    mask = Image.new("L", (t, t), 0)
    ImageDraw.Draw(mask).ellipse([0,0,t,t], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx-raio, cy-raio), av)
    anel = Image.new("RGBA", img.size, (0,0,0,0))
    ImageDraw.Draw(anel).ellipse(
        [cx-raio-4, cy-raio-4, cx+raio+4, cy+raio+4], outline=cor_anel, width=4)
    img.paste(anel, (0,0), anel)


async def gerar_canvas_perfil(perfil: dict, jogos: list, nivel: int) -> io.BytesIO:
    img  = Image.new("RGBA", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Fundo card esquerdo
    draw.rounded_rectangle([0, 0, 340, H], radius=0, fill=CARD)

    # Glow azul Steam suave
    glow = Image.new("RGBA", (W, H), (0,0,0,0))
    ImageDraw.Draw(glow).ellipse([-80, -80, 420, 420], fill=(*STEAM_AZUL, 18))
    glow = glow.filter(ImageFilter.GaussianBlur(80))
    img.paste(glow, (0,0), glow)

    # Borda ouro
    draw.rectangle([0,0,W-1,H-1], outline=(*OURO_ESCURO, 60), width=2)

    f_nome    = _fonte(52)
    f_sub     = _fonte(28)
    f_label   = _fonte(24)
    f_valor   = _fonte(30)
    f_jogo    = _fonte(26)
    f_horas   = _fonte(22)
    f_rodape  = _fonte(20)

    # ── Avatar ────────────────────────────────────────────────────────────────
    av_raw = await _baixar_imagem(perfil.get("avatarfull", ""))
    _circulo_img(img, av_raw, cx=170, cy=160, raio=100, cor_anel=STEAM_AZUL)

    # ── Nome / estado ─────────────────────────────────────────────────────────
    nome = (perfil.get("personaname") or "Desconhecido")[:18]
    _sombra(draw, (170, 290), nome, f_nome, BRANCO, anchor="mt")

    estado_cod = perfil.get("personastate", 0)
    estados = {0: ("⚫ Offline", CINZA), 1: ("🟢 Online", VERDE),
               2: ("🟡 Ocupado", OURO), 3: ("🟡 Ausente", OURO)}
    estado_txt, estado_cor = estados.get(estado_cod, ("⚫ Offline", CINZA))
    draw.text((170, 328), estado_txt, fill=estado_cor, font=f_sub, anchor="mt")

    # ── Nível Steam ───────────────────────────────────────────────────────────
    draw.rounded_rectangle([110, 358, 230, 392], radius=10,
                            fill=(*STEAM_AZUL, 40), outline=(*STEAM_AZUL, 120), width=1)
    draw.text((170, 375), f"Nível Steam  {nivel}", fill=STEAM_AZUL, font=f_label, anchor="mm")

    # ── Divisor vertical ──────────────────────────────────────────────────────
    draw.line([(350, 30), (350, H-30)], fill=(*OURO_ESCURO, 60), width=1)

    # ── Jogos recentes ────────────────────────────────────────────────────────
    _sombra(draw, (390, 36), "Jogados recentemente", f_sub, OURO_SUAVE, anchor="lm")
    draw.line([(390, 52), (W-40, 52)], fill=(*OURO_ESCURO, 50), width=1)

    if jogos:
        async with aiohttp.ClientSession() as session:
            for idx, jogo in enumerate(jogos[:3]):
                y_base = 72 + idx * 138
                app_id = jogo.get("appid", "")
                nome_j = (jogo.get("name") or f"App {app_id}")[:28]
                horas  = jogo.get("playtime_forever", 0) // 60
                h2sem  = jogo.get("playtime_2weeks", 0) // 60

                # Capa do jogo
                capa_url = f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg"
                capa_raw = await _baixar_imagem(capa_url)
                try:
                    capa = Image.open(io.BytesIO(capa_raw)).convert("RGBA")
                    capa = capa.resize((180, 84), Image.LANCZOS)
                    # Cantos arredondados na capa
                    mask_c = Image.new("L", (180, 84), 0)
                    ImageDraw.Draw(mask_c).rounded_rectangle([0,0,180,84], radius=8, fill=255)
                    capa.putalpha(mask_c)
                    img.paste(capa, (390, y_base), capa)
                except Exception:
                    draw.rounded_rectangle([390, y_base, 570, y_base+84],
                                           radius=8, fill=CARD)

                # Nome e horas
                tx = 586
                _sombra(draw, (tx, y_base+14), nome_j, f_jogo, BRANCO, anchor="lm")
                draw.text((tx, y_base+44),
                          f"⏱ {horas}h no total", fill=CINZA, font=f_horas, anchor="lm")
                if h2sem > 0:
                    draw.text((tx, y_base+64),
                              f"🕹 {h2sem}h nas últimas 2 sem.", fill=STEAM_AZUL, font=f_horas, anchor="lm")

                # Separador entre jogos
                if idx < 2:
                    draw.line([(390, y_base+100), (W-40, y_base+100)],
                              fill=(*OURO_ESCURO, 30), width=1)
    else:
        draw.text((W//2 + 80, H//2),
                  "Perfil privado ou sem jogos recentes",
                  fill=CINZA, font=f_label, anchor="mm")

    # ── Rodapé ────────────────────────────────────────────────────────────────
    draw.line([(30, H-38), (W-30, H-38)], fill=(*OURO_ESCURO, 40), width=1)
    _sombra(draw, (W//2, H-18),
            "Rogerinho  •  rogerinho-bot.vercel.app",
            f_rodape, OURO_ESCURO, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ── Comando /steam ─────────────────────────────────────────────────────────────

def registrar(bot):

    steam_group = app_commands.Group(name="steam", description="Integração com Steam")

    @steam_group.command(name="conectar", description="Conecta sua conta Steam ao Rogerinho")
    @app_commands.describe(perfil="Link do seu perfil Steam (ex: steamcommunity.com/id/seunome)")
    async def steam_conectar(interaction: discord.Interaction, perfil: str):
        await interaction.response.defer(ephemeral=True)

        if not STEAM_KEY:
            await interaction.followup.send(
                "❌ Steam API Key não configurada. Peça ao dono do bot para adicionar `STEAM_API_KEY` no `.env`.",
                ephemeral=True)
            return

        steam_id = await resolver_steamid(perfil)
        if not steam_id:
            await interaction.followup.send(
                "❌ Não consegui identificar este perfil Steam.\n"
                "Cole o link completo, ex: `https://steamcommunity.com/id/seunome`",
                ephemeral=True)
            return

        user_id = str(interaction.user.id)

        # Salva no banco
        guild_id = str(interaction.guild_id)
        await database.db_insert("steam_perfis", {
            "user_id":              user_id,
            "guild_id":             guild_id,
            "steam_id":             steam_id,
            "ultima_conquista_id":  None,
            "ultima_verificacao":   int(time.time()),
        }, upsert=True)

        # Gera o card
        dados_perfil = await buscar_perfil(steam_id)
        jogos        = await buscar_jogos_recentes(steam_id)
        nivel        = await buscar_nivel(steam_id)

        if not dados_perfil:
            await interaction.followup.send(
                "❌ Perfil encontrado mas retornou vazio. Verifique se o perfil é público.",
                ephemeral=True)
            return

        buf    = await gerar_canvas_perfil(dados_perfil, jogos, nivel)
        arquivo = discord.File(fp=buf, filename="steam_perfil.png")

        embed = discord.Embed(
            title="✅ Steam conectada!",
            description=(
                f"Conta **{dados_perfil.get('personaname', '?')}** vinculada com sucesso.\n\n"
                "Use `/steam perfil` a qualquer momento para ver seu card.\n"
                "Suas conquistas serão monitoradas automaticamente! 🏆"
            ),
            color=0x66C0F4
        )
        embed.set_image(url="attachment://steam_perfil.png")

        await interaction.followup.send(embed=embed, file=arquivo, ephemeral=True)

    @steam_group.command(name="perfil", description="Veja o card Steam de alguém")
    @app_commands.describe(usuario="Usuário (deixe vazio para ver o seu)")
    async def steam_perfil(interaction: discord.Interaction,
                           usuario: discord.Member = None):
        await interaction.response.defer()

        alvo    = usuario or interaction.user
        user_id = str(alvo.id)

        row = await database.db_select("steam_perfis", {"user_id": user_id})
        if not row:
            nome = "Você" if alvo == interaction.user else alvo.display_name
            await interaction.followup.send(
                f"❌ {nome} ainda não conectou a conta Steam.\n"
                f"Use `/steam conectar` para vincular.",
                ephemeral=True)
            return

        if not STEAM_KEY:
            await interaction.followup.send("❌ Steam API Key não configurada.", ephemeral=True)
            return

        steam_id     = row[0]["steam_id"]
        dados_perfil = await buscar_perfil(steam_id)
        jogos        = await buscar_jogos_recentes(steam_id)
        nivel        = await buscar_nivel(steam_id)

        buf    = await gerar_canvas_perfil(dados_perfil, jogos, nivel)
        arquivo = discord.File(fp=buf, filename="steam_perfil.png")

        embed = discord.Embed(color=0x66C0F4)
        embed.set_author(
            name=f"Steam • {dados_perfil.get('personaname', alvo.display_name)}",
            icon_url="https://upload.wikimedia.org/wikipedia/commons/8/83/Steam_icon_logo.svg"
        )
        embed.set_image(url="attachment://steam_perfil.png")
        embed.set_footer(text="Rogerinho  •  /steam conectar para vincular sua conta")

        await interaction.followup.send(embed=embed, file=arquivo)

    # ── Config: canal de conquistas ────────────────────────────────────────────

    config_group = app_commands.Group(
        name="config",
        description="Configurações do servidor"
    )

    steam_config = app_commands.Group(
        name="steam",
        description="Configurações da integração Steam",
        parent=config_group
    )

    @steam_config.command(
        name="canal",
        description="Define o canal onde as conquistas Steam serão anunciadas"
    )
    @app_commands.describe(canal="Canal de texto para os anúncios de conquistas")
    @app_commands.checks.has_permissions(administrator=True)
    async def config_steam_canal(
        interaction: discord.Interaction,
        canal: discord.TextChannel
    ):
        guild_id = str(interaction.guild_id)

        await database.db_insert(
            "config_canais",
            {"guild_id": guild_id, "canal_conquistas_steam": str(canal.id)},
            upsert=True
        )

        embed = discord.Embed(
            title="✅  Canal de conquistas configurado!",
            description=(
                f"Conquistas Steam serão anunciadas em {canal.mention}.\n\n"
                "Certifique-se de que o Rogerinho tem permissão de **Enviar Mensagens** nesse canal."
            ),
            color=0x66C0F4
        )
        embed.set_footer(text="Rogerinho Steam  •  /steam conectar para vincular sua conta")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @config_steam_canal.error
    async def config_steam_canal_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** para configurar isso.", ephemeral=True)

    bot.tree.add_command(steam_group)

    # Registra /config steam canal só se o grupo /config ainda não existir
    existing = bot.tree.get_command("config")
    if existing is None:
        bot.tree.add_command(config_group)
