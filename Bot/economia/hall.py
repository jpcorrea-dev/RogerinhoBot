import discord
import aiohttp
import io
import os
import random
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import database
from i18n import t
from utils.visual import cores, rodape_padrao

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

W, H = 1000, 1500

# ── Paleta "Neon Arcade" — mesmo tema do cartão de perfil ─────────────────────
FUNDO_ESCURO = (12, 8, 24)
ROXO_NEON    = (157, 78, 221)
AZUL_NEON    = (0, 229, 255)
BRANCO       = (255, 255, 255)

CORES_MEDALHA = {
    1: (255, 200, 40),    # ouro
    2: (205, 213, 227),   # prata
    3: (207, 142, 74),    # bronze
}


def _fonte(nome, tamanho):
    try:
        return ImageFont.truetype(os.path.join(BASE_DIR, "fontes", nome), tamanho)
    except Exception:
        return ImageFont.load_default()


def _fundo_neon(img):
    """Gradiente escuro + luzes neon + estrelas — igual ao cartão de perfil, pra manter a mesma cara."""
    w, h = img.size
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, h], fill=FUNDO_ESCURO)

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([-280, -180, 380, 480], fill=(*ROXO_NEON, 55))
    g.ellipse([w - 380, h - 600, w + 180, h], fill=(*AZUL_NEON, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(100))
    img.paste(glow, (0, 0), glow)

    rng = random.Random(7)
    for _ in range(80):
        x, y = rng.randint(0, w), rng.randint(0, h)
        sz = rng.choice([1, 1, 2])
        al = rng.randint(20, 90)
        draw.ellipse([x, y, x + sz, y + sz], fill=(*BRANCO, al))


def _painel_vidro(img, x1, y1, x2, y2, raio=22, cor_borda=None, tint=(255, 255, 255, 12)):
    """Painel glassmorphism — mesma técnica usada no cartão de perfil."""
    regiao = img.crop((x1, y1, x2, y2)).convert("RGBA")
    regiao_borrada = regiao.filter(ImageFilter.GaussianBlur(10))
    vidro = Image.new("RGBA", (x2 - x1, y2 - y1), tint)
    mask = Image.new("L", (x2 - x1, y2 - y1), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, x2 - x1, y2 - y1], radius=raio, fill=255)
    painel = Image.alpha_composite(regiao_borrada, vidro)
    if cor_borda:
        ImageDraw.Draw(painel).rounded_rectangle(
            [1, 1, x2 - x1 - 2, y2 - y1 - 2], radius=raio, outline=(*cor_borda, 170), width=2)
    img.paste(painel, (x1, y1), mask)


def _anel_glow(img, cx, cy, raio, cor, espessura=8):
    """Anel neon com brilho por trás do avatar."""
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        [cx - raio - 6, cy - raio - 6, cx + raio + 6, cy + raio + 6],
        outline=(*cor, 180), width=espessura + 10)
    glow = glow.filter(ImageFilter.GaussianBlur(8))
    img.paste(glow, (0, 0), glow)

    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(anel).ellipse([cx - raio, cy - raio, cx + raio, cy + raio], outline=cor, width=espessura)
    img.paste(anel, (0, 0), anel)


def _coroa(img, cx, cy, cor=(255, 200, 40)):
    """Coroa vetorial simples pro 1º lugar, com gemas neon e brilhos."""
    d = ImageDraw.Draw(img)
    pts = [
        (cx - 45, cy + 20), (cx - 45, cy - 10), (cx - 22, cy + 8),
        (cx, cy - 25), (cx + 22, cy + 8), (cx + 45, cy - 10),
        (cx + 45, cy + 20),
    ]
    d.polygon(pts, fill=cor, outline=(120, 85, 10))
    d.rectangle([cx - 45, cy + 15, cx + 45, cy + 28], fill=cor, outline=(120, 85, 10))
    for px, py in [(cx - 45, cy - 12), (cx, cy - 27), (cx + 45, cy - 12)]:
        d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 59, 107))
    for sx, sy in [(cx - 72, cy - 22), (cx + 72, cy - 18), (cx - 18, cy - 48), (cx + 32, cy - 50)]:
        d.line([sx - 6, sy, sx + 6, sy], fill=(255, 255, 255), width=2)
        d.line([sx, sy - 6, sx, sy + 6], fill=(255, 255, 255), width=2)


async def gerar_ranking_canvas(bot, dados_ranking):
    base = Image.new("RGBA", (W, H), FUNDO_ESCURO)
    _fundo_neon(base)

    f_nomes_top  = _fonte("DejaVuSans-Bold.ttf", 42)
    f_valor_top  = _fonte("Jersey10-Regular.ttf", 36)
    f_nomes_row  = _fonte("DejaVuSans-Bold.ttf", 34)
    f_valor_row  = _fonte("Jersey10-Regular.ttf", 32)
    f_numero_row = _fonte("Jersey10-Regular.ttf", 58)

    pos_top   = {1: (428, 127), 2: (143, 179), 3: (715, 230)}
    posicoes  = {4: (129, 604), 5: (136, 710), 6: (135, 833), 7: (137, 955),
                 8: (137, 1077), 9: (137, 1200), 10: (137, 1322)}

    # Cartões do pódio, desenhados antes dos avatares (ordem 2,3,1 pra dar profundidade ao 1º)
    for i in (2, 3, 1):
        pos = pos_top[i]
        cx = pos[0] + 70
        cor = CORES_MEDALHA[i]
        _painel_vidro(base, cx - 118, pos[1] - 50, cx + 118, pos[1] + 300, raio=24, cor_borda=cor)
        if i == 1:
            _coroa(base, cx, pos[1] - 65, cor=cor)

    async with aiohttp.ClientSession() as session:
        for i, row in enumerate(dados_ranking, start=1):
            user_id, nome, pontos = row["user_id"], row["nome"], row["pontos"]
            user = bot.get_user(int(user_id))
            if not user:
                try: user = await bot.fetch_user(int(user_id))
                except: user = None
            avatar_url = user.display_avatar.with_size(256).url if user else bot.user.display_avatar.url
            async with session.get(avatar_url) as resp:
                if resp.status != 200:
                    continue
                avatar = Image.open(io.BytesIO(await resp.read())).convert("RGBA")

                if i <= 3:
                    tamanho = 140
                    pos = pos_top[i]
                    cx, cy = pos[0] + tamanho // 2, pos[1] + tamanho // 2
                    cor = CORES_MEDALHA[i]

                    _anel_glow(base, cx, cy, tamanho // 2 + 6, cor, espessura=7)

                    av = avatar.resize((tamanho, tamanho), Image.LANCZOS)
                    mask = Image.new("L", (tamanho, tamanho), 0)
                    ImageDraw.Draw(mask).ellipse((0, 0, tamanho, tamanho), fill=255)
                    av.putalpha(mask)
                    base.paste(av, pos, av)

                    draw = ImageDraw.Draw(base)
                    draw.ellipse([cx - 18, pos[1] + tamanho + 8, cx + 18, pos[1] + tamanho + 44],
                                 fill=cor, outline=(0, 0, 0, 120))
                    draw.text((cx, pos[1] + tamanho + 26), str(i), fill=(25, 18, 5),
                               font=f_valor_top, anchor="mm")
                    draw.text((cx, pos[1] + tamanho + 95),  nome[:12],       fill=BRANCO, font=f_nomes_top, anchor="mm")
                    draw.text((cx, pos[1] + tamanho + 150), f"{pontos} pts", fill=cor,    font=f_valor_top, anchor="mm")
                else:
                    tamanho = 65
                    coords = posicoes.get(i, (138, 604))
                    row_y1, row_y2 = coords[1] - 15, coords[1] + tamanho + 15
                    _painel_vidro(base, 40, row_y1, W - 40, row_y2, raio=20, cor_borda=AZUL_NEON, tint=(255, 255, 255, 8))

                    draw = ImageDraw.Draw(base)
                    draw.text((85, coords[1] + tamanho // 2), str(i), fill=AZUL_NEON, font=f_numero_row, anchor="mm")

                    _anel_glow(base, coords[0] + tamanho // 2, coords[1] + tamanho // 2, tamanho // 2 + 4, AZUL_NEON, espessura=4)

                    av = avatar.resize((tamanho, tamanho), Image.LANCZOS)
                    mask = Image.new("L", (tamanho, tamanho), 0)
                    ImageDraw.Draw(mask).ellipse((0, 0, tamanho, tamanho), fill=255)
                    av.putalpha(mask)
                    base.paste(av, coords, av)

                    draw = ImageDraw.Draw(base)
                    draw.text((230, coords[1] + tamanho // 2), nome[:15], fill=BRANCO, font=f_nomes_row, anchor="lm")
                    draw.text((W - 75, coords[1] + tamanho // 2), f"{pontos} pts", fill=AZUL_NEON, font=f_valor_row, anchor="rm")

    buffer = io.BytesIO()
    base.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer

async def atualizar_hall_da_fama(bot, servidor):
    guild_id = str(servidor.id)
    config   = await database.get_config(guild_id)
    if not config or not config.get("canal_ranking"): return

    canal_rank = bot.get_channel(int(config["canal_ranking"]))
    if not canal_rank: return

    ordenado = await database.db_select("ranking", {"id_servidor": guild_id},
                                        limit=10, order="pontos.desc")
    if not ordenado: return

    imagem_buffer = await gerar_ranking_canvas(bot, ordenado)
    arquivo = discord.File(fp=imagem_buffer, filename="hall.png")

    embed = discord.Embed(title=await t(guild_id,"hall_titulo"),
                          description=await t(guild_id,"hall_desc"), color=cores.PREMIUM)
    embed.set_image(url="attachment://hall.png")
    rodape_padrao(embed, bot=bot)

    id_msg = config.get("id_mensagem_ranking")
    if id_msg:
        try:
            msg_antiga = await canal_rank.fetch_message(int(id_msg))
            await msg_antiga.delete()
        except: pass

    try:
        nova_msg = await canal_rank.send(embed=embed, file=arquivo)
        await database.db_update("config_canais",
            {"guild_id": guild_id}, {"id_mensagem_ranking": nova_msg.id})
    except Exception as e:
        print(f"❌ Erro Hall da Fama: {e}")
