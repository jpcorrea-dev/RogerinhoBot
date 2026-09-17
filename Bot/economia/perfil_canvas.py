import io
import os
import time
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from config import VERSAO

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta Premium (alinhada ao tema Neon Arcade do bot) ──────────────────────
AZUL_ESCURO  = (12,  8,  24)    # Fundo base profundo (levemente arroxeado)
AZUL_MEDIO   = (24,  16, 50)    # Gradiente
AZUL_DISCORD = (0, 229, 255)    # Azul neon — anel do avatar e barra de progresso
AZUL_CLARO   = (120, 210, 255)  # Azul neon mais claro — valor do card "NÍVEL"
ROXO_VIBRANTE= (157,  78, 221)  # Roxo neon — cor principal, luz de fundo
DOURADO      = (255, 184,   0)  # Título, ranking e destaque premium
BRANCO       = (255, 255, 255)
CINZA_CLARO  = (200, 205, 230)
CINZA_TEXTO  = (150, 155, 180)

W, H = 640, 880

def carregar_fonte(tamanho, negrito=False):
    nomes = ["BebasNeue-Regular.ttf", "Jersey10-Regular.ttf"]
    for nome in nomes:
        try:
            return ImageFont.truetype(os.path.join(BASE_DIR, "fontes", nome), tamanho)
        except Exception:
            pass
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", tamanho)
    except Exception:
        return ImageFont.load_default()


def carregar_fonte_nome(tamanho):
    """Fonte com suporte a caracteres especiais para nomes de usuário."""
    for nome in ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]:
        caminho = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(caminho):
            try:
                return ImageFont.truetype(caminho, tamanho)
            except Exception:
                pass
    for caminho in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except Exception:
            pass
    return carregar_fonte(tamanho)

def limpar_texto(texto: str) -> str:
    return ''.join(
        c for c in texto
        if ord(c) < 65536
        and not (0x1F300 <= ord(c) <= 0x1FBFF)
        and not (0x2600 <= ord(c) <= 0x27BF)
        and not (0xFE00 <= ord(c) <= 0xFE0F)
    )


def desenhar_fundo_premium(img):
    """Fundo com gradiente radial e luzes neon (Efeito Vitrine)"""
    w, h = img.size
    draw = ImageDraw.Draw(img)
    # Fundo escuro base
    draw.rectangle([0, 0, w, h], fill=AZUL_ESCURO)

    # Criando luzes neon borradas no fundo
    glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g_draw = ImageDraw.Draw(glow_layer)
    
    # Luz roxa no topo direito
    g_draw.ellipse([w-300, -100, w+100, 300], fill=(*ROXO_VIBRANTE, 60))
    # Luz azul no canto inferior esquerdo
    g_draw.ellipse([-200, h-400, 200, h], fill=(*AZUL_DISCORD, 50))
    
    # Aplica um mega blur para espalhar a luz
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(80))
    img.paste(glow_layer, (0, 0), glow_layer)

    # Partículas sutis
    import random
    rng = random.Random(42)
    for _ in range(40):
        x = rng.randint(0, w)
        y = rng.randint(0, h)
        sz = rng.choice([1, 2])
        al = rng.randint(20, 100)
        draw.ellipse([x, y, x+sz, y+sz], fill=(*BRANCO, al))

def criar_painel_glassmorphism(bg_img, x1, y1, x2, y2, raio=20, tint=(255, 255, 255, 10)):
    """Cria o efeito de vidro fosco com sombra de profundidade."""
    # 1. Sombra projetada (Drop shadow)
    shadow = Image.new("RGBA", bg_img.size, (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    s_draw.rounded_rectangle([x1+5, y1+15, x2+5, y2+15], radius=raio, fill=(0, 0, 0, 80))
    shadow = shadow.filter(ImageFilter.GaussianBlur(15))
    bg_img.paste(shadow, (0, 0), shadow)

    # 2. Recorta e borra o fundo (Efeito de refração do vidro)
    regiao = bg_img.crop((x1, y1, x2, y2))
    regiao_borrada = regiao.filter(ImageFilter.GaussianBlur(12)).convert("RGBA")

    # 3. Cria a máscara arredondada e a película translúcida
    vidro = Image.new("RGBA", (x2-x1, y2-y1), tint)
    mask = Image.new("L", (x2-x1, y2-y1), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, x2-x1, y2-y1], radius=raio, fill=255)
    
    # Junta o fundo borrado com a película
    painel_final = Image.alpha_composite(regiao_borrada, vidro)

    # 4. Borda de brilho (Reflexo da luz no vidro)
    borda = Image.new("RGBA", painel_final.size, (0, 0, 0, 0))
    b_draw = ImageDraw.Draw(borda)
    b_draw.rounded_rectangle([1, 1, x2-x1-2, y2-y1-2], radius=raio, outline=(255, 255, 255, 40), width=1)
    painel_final = Image.alpha_composite(painel_final, borda)

    # Cola no fundo principal
    bg_img.paste(painel_final, (x1, y1), mask)

def desenhar_avatar_premium(img, avatar_bytes, cx, cy, raio=95):
    """Avatar com sombra projetada e anel neon grosso."""
    from PIL import Image as PILImage
    try:
        av = PILImage.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio*2, raio*2))
    except Exception:
        av = PILImage.new("RGBA", (raio*2, raio*2), AZUL_MEDIO)

    # Sombra do avatar
    shadow = PILImage.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([cx-raio-10, cy-raio-5, cx+raio+10, cy+raio+25], fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(15))
    img.paste(shadow, (0, 0), shadow)

    # Máscara e colagem do avatar
    mask = PILImage.new("L", (raio*2, raio*2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio*2, raio*2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

    # Anel Neon
    anel = PILImage.new("RGBA", img.size, (0, 0, 0, 0))
    a_draw = ImageDraw.Draw(anel)
    espessura = 6
    a_draw.ellipse([cx-raio-espessura//2, cy-raio-espessura//2, cx+raio+espessura//2, cy+raio+espessura//2], outline=AZUL_DISCORD, width=espessura)
    img.paste(anel, (0, 0), anel)

def desenhar_texto_sombra(draw, xy, texto, font, fill, anchor="la"):
    """Desenha texto com uma leve sombra para garantir leitura 100% nítida."""
    x, y = xy
    draw.text((x+2, y+2), texto, fill=(0, 0, 0, 180), font=font, anchor=anchor)
    draw.text((x, y), texto, fill=fill, font=font, anchor=anchor)

def desenhar_barra_progresso(draw, x, y, w, h, progresso, cor_fill):
    """Desenha uma barra de progresso arredondada."""
    # Fundo da barra
    draw.rounded_rectangle([x, y, x+w, y+h], radius=h//2, fill=(0, 0, 0, 100))
    # Preenchimento
    if progresso > 0:
        fill_w = max(h, int(w * progresso)) # Minimo é o tamanho do raio
        draw.rounded_rectangle([x, y, x+fill_w, y+h], radius=h//2, fill=cor_fill)

async def gerar_perfil_canvas(
    usuario_nome: str,
    avatar_bytes: bytes,
    posicao,
    pontos: int,
    coins: int,
    partidas: int,
    titulo: str,
    boost_expira: int = 0,
    boost_valor: str = "",
) -> io.BytesIO:

    # A altura da imagem cresce um pouco quando o painel de boost vai ser
    # exibido, pra ele nunca sobrepor o rodapé.
    agora      = int(time.time())
    boost_ativo = boost_expira > agora
    H_final    = H + (100 if boost_ativo else 0)

    img  = Image.new("RGBA", (W, H_final), AZUL_ESCURO)
    draw = ImageDraw.Draw(img)
    ICON_SIZE = 36
    def carregar_icone(nome):
        try:
            path = os.path.join(BASE_DIR, "img", "perfil", nome)
            ic   = Image.open(path).convert("RGBA").resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
            return ic
        except Exception:
            return None

    icone_ranking  = carregar_icone("ranking.png")
    icone_coins    = carregar_icone("coins.png")
    icone_partidas = carregar_icone("partidas.png")
    icone_level    = carregar_icone("level.png")

    # 1. Fundo Premium
    desenhar_fundo_premium(img)

    # Fontes
    f_nome   = carregar_fonte_nome(38)
    f_titulo = carregar_fonte(24)
    f_label  = carregar_fonte(20)
    f_valor  = carregar_fonte(36)
    f_pequena= carregar_fonte(18)

    # 2. Avatar
    cx, cy = W // 2, 180
    desenhar_avatar_premium(img, avatar_bytes, cx, cy, raio=95)
    draw = ImageDraw.Draw(img)

    # 3. Nome e Título
    nome = limpar_texto(usuario_nome)[:20]
    desenhar_texto_sombra(draw, (W // 2, cy + 125), nome, f_nome, BRANCO, anchor="mm")

    # Pill Box do Título
    titulo_limpo = limpar_texto(titulo) or "SEM TÍTULO"
    t_bbox = draw.textbbox((0,0), titulo_limpo, font=f_titulo)
    t_w = t_bbox[2] - t_bbox[0]
    box_w = max(180, t_w + 60)
    
    # Glass pill
    criar_painel_glassmorphism(img, W//2 - box_w//2, cy + 155, W//2 + box_w//2, cy + 195, raio=20, tint=(*DOURADO, 20))
    draw = ImageDraw.Draw(img)
    desenhar_texto_sombra(draw, (W // 2, cy + 175), titulo_limpo, f_titulo, DOURADO, anchor="mm")

    # 4. Painel de Status (Grid 2x2)
    # Em vez de linhas horizontais, montamos 4 cards estilosos
    start_y = cy + 240
    gap_x = 20
    gap_y = 20
    card_w = (W - 80 - gap_x) // 2
    card_h = 110

    coords_cards = [
        (40,                    start_y, "RANKING",  str(posicao) + "º" if str(posicao).isdigit() else posicao, DOURADO,   icone_ranking),
        (40 + card_w + gap_x,  start_y, "COINS",    f"{coins:,}".replace(",", "."),                            BRANCO,    icone_coins),
        (40,                    start_y + card_h + gap_y, "PARTIDAS", str(partidas),                            BRANCO,    icone_partidas),
        (40 + card_w + gap_x,  start_y + card_h + gap_y, "NÍVEL",    f"{pontos // 100}",                       AZUL_CLARO, icone_level),
    ]

    ICON_SIZE = 48

    for x, y, label, valor, cor_v, icone in coords_cards:
        criar_painel_glassmorphism(img, x, y, x + card_w, y + card_h, raio=16)
        draw = ImageDraw.Draw(img)

        # Label no topo
        desenhar_texto_sombra(draw, (x + 20, y + 25), label, f_label, CINZA_TEXTO, anchor="ls")

        # Ícone + valor na mesma linha
        if icone:
            ic = icone.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
            ic_y = y + card_h - ICON_SIZE - 16
            img.paste(ic, (x + 16, ic_y), ic)
            draw = ImageDraw.Draw(img)
            # Valor deslocado para direita do ícone
            desenhar_texto_sombra(draw, (x + 16 + ICON_SIZE + 10, ic_y + ICON_SIZE // 2 + 2), valor, f_valor, cor_v, anchor="lm")
        else:
            desenhar_texto_sombra(draw, (x + 20, y + 75), valor, f_valor, cor_v, anchor="ls")

    # 5. Barra de Progresso de Pontos (Full Width)
    bar_y = start_y + (card_h * 2) + (gap_y * 2) + 10
    criar_painel_glassmorphism(img, 40, bar_y, W - 40, bar_y + 110, raio=16)
    draw = ImageDraw.Draw(img)
    
    nivel_atual = pontos // 100
    prox_nivel_pts = (nivel_atual + 1) * 100
    progresso_pct = (pontos % 100) / 100.0

    desenhar_texto_sombra(draw, (60, bar_y + 35), "PROGRESSO DOS PONTOS", f_label, CINZA_TEXTO, anchor="ls")
    desenhar_texto_sombra(draw, (W - 60, bar_y + 35), f"{pontos} / {prox_nivel_pts} PTS", f_label, BRANCO, anchor="rs")
    
    desenhar_barra_progresso(draw, 60, bar_y + 55, W - 120, 20, progresso_pct, AZUL_DISCORD)

    # 6. Painel de Boost (Opcional, só renderiza se ativo)
    if boost_ativo:
        b_y = bar_y + 130
        criar_painel_glassmorphism(img, 40, b_y, W - 40, b_y + 80, raio=16, tint=(*DOURADO, 15))
        draw = ImageDraw.Draw(img)
        
        restante = boost_expira - agora
        horas = restante // 3600
        mins = (restante % 3600) // 60
        boost_limpo = limpar_texto(boost_valor or "Boost Ativo")
        
        desenhar_texto_sombra(draw, (W//2, b_y + 30), f"⚡ {boost_limpo.upper()}", f_label, DOURADO, anchor="mm")
        desenhar_texto_sombra(draw, (W//2, b_y + 55), f"Expira em {horas}h {mins}m", f_pequena, CINZA_CLARO, anchor="mm")

    # 7. Rodapé e Borda Externa
    draw.text((W // 2, H_final - 25), f"ROGERINHO {VERSAO}", fill=(*CINZA_TEXTO, 120), font=f_pequena, anchor="mm")
    
    # Borda sutil em volta da imagem inteira
    ImageDraw.Draw(img).rounded_rectangle([1, 1, W-2, H_final-2], radius=16, outline=(255,255,255,20), width=2)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer