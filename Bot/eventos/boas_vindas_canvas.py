import io
import os
import asyncio
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta de Cores ──────────────────────────────────────────────────────────
AZUL_ESCURO   = (10,  12,  28)
AZUL_DISCORD  = (88, 101, 242)
VERMELHO_SAIDA= (220,  50,  50)
BRANCO        = (255, 255, 255)
CINZA_CLARO   = (225, 230, 245)


W, H = 800, 400

# ── Layouts prontos (customização Pro) ────────────────────────────────────────
# Cada preset define posição/âncora do avatar, título e nome.
# anchor no Pillow: "mt" = centralizado horiz., topo vert. | "lt" = esquerda, topo.
LAYOUTS = {
    "classico": {
        "avatar": (W // 2, 125, 80),
        "titulo": (W // 2, 235, "mt", 720),
        "nome":   (W // 2, 305, "mt", 720),
    },
    "lado_a_lado": {
        "avatar": (150, 200, 90),
        "titulo": (280, 150, "lt", 500),
        "nome":   (280, 225, "lt", 500),
    },
    "compacto": {
        "avatar": (W // 2, 95, 55),
        "titulo": (W // 2, 175, "mt", 720),
        "nome":   (W // 2, 225, "mt", 720),
    },
}


def _ajustar_fonte_e_texto(draw, texto, tamanho_inicial, largura_max, fonte_loader, tamanho_minimo=18):
    """Encolhe a fonte progressivamente até o texto caber em largura_max. Se
    mesmo no tamanho mínimo ainda não couber (texto extremamente longo/largo),
    corta com reticências — garante que nunca vaza pra fora do canvas."""
    tamanho = tamanho_inicial
    fonte = fonte_loader(tamanho)
    while tamanho > tamanho_minimo and draw.textbbox((0, 0), texto, font=fonte)[2] > largura_max:
        tamanho -= 2
        fonte = fonte_loader(tamanho)

    texto_final = texto
    while draw.textbbox((0, 0), texto_final, font=fonte)[2] > largura_max and len(texto_final) > 1:
        texto_final = texto_final[:-1].rstrip()
        candidato = texto_final + "…"
        if draw.textbbox((0, 0), candidato, font=fonte)[2] <= largura_max:
            texto_final = candidato
            break
    return fonte, texto_final


def carregar_fonte(tamanho):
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


# ── Fontes de título selecionáveis (customização Pro) ─────────────────────────
FONTES_TITULO = {
    "impacto":  "DejaVuSans-Bold.ttf",         # padrão atual — grosso e robusto
    "classica": "DejaVuSans.ttf",               # mais fina e elegante
    "bebas":    "BebasNeue-Regular.ttf",        # condensada, estilo pôster
    "retro":    "Jersey10-Regular.ttf",         # estilo pixelado retrô
    "billo":    "BILLO___.TTF",                 # grafite/urbana
    "agua":     "Blue Water.otf",               # gotejante, estilo aquático
    "guerreiro":"Fighting Spirit 2 bold.otf",   # estilo action/fighting game
}


def carregar_fonte_titulo(tamanho, chave: str = None):
    """Carrega a fonte do título com base na chave escolhida no painel.
    Chave inválida/ausente cai no padrão ('impacto')."""
    nome_arquivo = FONTES_TITULO.get(chave) or FONTES_TITULO["impacto"]
    caminho = os.path.join(BASE_DIR, "fontes", nome_arquivo)
    try:
        return ImageFont.truetype(caminho, tamanho)
    except Exception:
        return carregar_fonte_nome(tamanho)


def _hex_para_rgb(hex_str: str, padrao=(255, 255, 255)):
    try:
        h = hex_str.lstrip("#")
        if len(h) != 6:
            return padrao
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return padrao


def carregar_fonte_nome(tamanho):
    """Fonte robusta com suporte a caracteres especiais e maior impacto visual."""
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
        and not (0x2600  <= ord(c) <= 0x27BF)
        and not (0xFE00  <= ord(c) <= 0xFE0F)
    )


def desenhar_fundo_padrao(img, cor_acento):
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, H], fill=AZUL_ESCURO)

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g    = ImageDraw.Draw(glow)
    g.ellipse([W - 300, -80, W + 80, 220], fill=(*cor_acento, 55))
    g.ellipse([-150, H - 180, 220, H + 80], fill=(*AZUL_DISCORD, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img.paste(glow, (0, 0), glow)


def desenhar_avatar(img, avatar_bytes, cx, cy, raio=80, cor_anel=AZUL_DISCORD):
    """Avatar maior e imponente com sombra projetada mais profunda."""
    try:
        av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio * 2, raio * 2))
    except Exception:
        av = Image.new("RGBA", (raio * 2, raio * 2), (40, 40, 80, 255))

    # Sombra do avatar
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(
        [cx - raio - 8, cy - raio - 5, cx + raio + 8, cy + raio + 15],
        fill=(0, 0, 0, 130)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    img.paste(shadow, (0, 0), shadow)

    # Máscara redonda
    mask = Image.new("L", (raio * 2, raio * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio * 2, raio * 2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

    # Anel neon externo
    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    esp  = 5
    ImageDraw.Draw(anel).ellipse(
        [cx - raio - esp, cy - raio - esp, cx + raio + esp, cy + raio + esp],
        outline=cor_anel, width=esp
    )
    img.paste(anel, (0, 0), anel)


def texto_sombra(draw, xy, texto, font, fill, anchor="mt"):
    x, y = xy
    # Sombra mais nítida para destacar bem em qualquer imagem de fundo
    draw.text((x + 3, y + 3), texto, fill=(0, 0, 0, 220), font=font, anchor=anchor)
    draw.text((x, y), texto, fill=fill, font=font, anchor=anchor)


async def _resolver_url_imgur(url: str, session) -> str:
    import re
    if "i.imgur.com" in url:
        return url
    match_img = re.search(r'imgur\.com/(?!a/|gallery/)([A-Za-z0-9]+)$', url)
    if match_img:
        return f"https://i.imgur.com/{match_img.group(1)}.png"
    match = re.search(r'imgur\.com/(?:a|gallery)/([A-Za-z0-9]+)', url)
    if match:
        album_id = match.group(1)
        for client_id in ["546c25a59c58ad7", "9aa5d74a0f41f5c"]:
            try:
                async with session.get(
                    f"https://api.imgur.com/3/album/{album_id}/images",
                    headers={"Authorization": f"Client-ID {client_id}"},
                    timeout=aiohttp.ClientTimeout(total=5)
                ) as r:
                    if r.status == 200:
                        data = await r.json()
                        imagens = data.get("data", [])
                        if imagens:
                            return imagens[0].get("link", url)
            except Exception:
                pass
    return url


async def _baixar_fundo(url: str) -> bytes | None:
    if not url:
        return None
    try:
        async with aiohttp.ClientSession() as s:
            url_resolvida = await _resolver_url_imgur(url, s)
            async with s.get(url_resolvida, timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status == 200:
                    if "image" in r.headers.get("Content-Type", ""):
                        return await r.read()
    except Exception as e:
        print(f"[FUNDO] Erro ao baixar imagem de fundo: {e}")
    return None


def aplicar_fundo_customizado(img: Image.Image, fundo_bytes: bytes) -> Image.Image:
    try:
        fundo = Image.open(io.BytesIO(fundo_bytes)).convert("RGBA")
        fundo = fundo.resize((W, H), Image.LANCZOS)

        # Overlay suave para dar contraste com as fontes brancas
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 40))
        fundo   = Image.alpha_composite(fundo, overlay)

        img.paste(fundo, (0, 0))
        return img
    except Exception:
        return img


# ── Gerador Principal (Estilo Koya Proporcional) ──────────────────────────────

MAX_FRAMES_GIF          = 24               # teto de frames — controla tempo de geração e tamanho do arquivo
TAMANHO_MAX_SAIDA_BYTES = 8 * 1024 * 1024   # 8MB — limite seguro de anexo no Discord


def _compor_frame(fundo_rgba, avatar_bytes, nome_limpo, layout_cfg, cor_acento, cor_anel,
                   texto_titulo, tamanho_titulo_base, fonte_titulo, cor_titulo_rgb, tamanho_nome_base):
    """Desenha avatar + textos + borda em cima de um fundo já pronto (WxH, RGBA).
    Reaproveitado tanto pra imagem estática quanto pra cada frame de um GIF animado."""
    img  = fundo_rgba.copy()
    draw = ImageDraw.Draw(img)

    ax, ay, araio = layout_cfg["avatar"]
    desenhar_avatar(img, avatar_bytes, cx=ax, cy=ay, raio=araio, cor_anel=cor_anel)

    tx, ty, anchor_t, lmax_t = layout_cfg["titulo"]
    f_titulo, texto_final = _ajustar_fonte_e_texto(draw, texto_titulo, tamanho_titulo_base, lmax_t,
                               lambda t: carregar_fonte_titulo(t, fonte_titulo))
    texto_sombra(draw, (tx, ty), texto_final, f_titulo, cor_titulo_rgb, anchor=anchor_t)

    nx, ny, anchor_n, lmax_n = layout_cfg["nome"]
    f_nome, nome_final = _ajustar_fonte_e_texto(draw, nome_limpo, tamanho_nome_base, lmax_n,
                             lambda t: carregar_fonte_nome(t))
    texto_sombra(draw, (nx, ny), nome_final, f_nome, CINZA_CLARO, anchor=anchor_n)

    ImageDraw.Draw(img).rounded_rectangle(
        [0, 0, W - 1, H - 1], radius=0, outline=(*cor_acento, 25), width=2
    )
    return img


def _amostrar_indices(n_frames, maximo):
    """Escolhe até 'maximo' índices espaçados uniformemente entre os frames
    originais (sempre inclui o primeiro). Evita gerar/gastar tempo com GIFs
    de dezenas/centenas de frames."""
    if n_frames <= maximo:
        return list(range(n_frames))
    return sorted(set(round(i * (n_frames - 1) / (maximo - 1)) for i in range(maximo)))


def _abrir_frames_gif(fundo_bytes, maximo=MAX_FRAMES_GIF):
    """Se fundo_bytes for um GIF animado, retorna (frames_rgba, duracoes_ms)
    já limitados a 'maximo' frames — senão retorna None (caminho estático)."""
    try:
        img = Image.open(io.BytesIO(fundo_bytes))
    except Exception:
        return None
    if not getattr(img, "is_animated", False) or getattr(img, "n_frames", 1) <= 1:
        return None

    n_frames      = img.n_frames
    indices       = _amostrar_indices(n_frames, maximo)
    indices_set   = set(indices)

    frames, duracoes = [], []
    duracao_acumulada = 0
    for i in range(n_frames):
        img.seek(i)
        duracao_acumulada += img.info.get("duration", 100) or 100
        if i in indices_set:
            frames.append(img.convert("RGBA").copy())
            duracoes.append(duracao_acumulada)
            duracao_acumulada = 0
    if duracao_acumulada > 0 and duracoes:
        duracoes[-1] += duracao_acumulada  # sobra do final, gruda no último frame

    return frames, duracoes


def _salvar_gif_animado(frames_compostos, duracoes_ms) -> bytes:
    buf = io.BytesIO()
    frames_rgb = [f.convert("RGB") for f in frames_compostos]  # sem transparência no resultado final
    frames_rgb[0].save(
        buf, format="GIF", save_all=True, append_images=frames_rgb[1:],
        duration=duracoes_ms, loop=0, optimize=True, disposal=2,
    )
    return buf.getvalue()


def _tentar_gerar_gif_animado(fundo_bytes, avatar_bytes, nome_limpo, layout_cfg, cor_acento, cor_anel,
                               texto_titulo, tamanho_titulo_base, fonte_titulo, cor_titulo_rgb, tamanho_nome_base):
    """Tenta gerar um GIF animado de verdade a partir do fundo. Retorna os
    bytes do GIF, ou None se o fundo não for animado / passar do limite de
    tamanho (nesses casos o chamador cai pro caminho estático)."""
    try:
        resultado = _abrir_frames_gif(fundo_bytes)
        if not resultado:
            return None
        frames_fundo, duracoes = resultado

        frames_finais = []
        for frame in frames_fundo:
            frame = frame.resize((W, H), Image.LANCZOS)
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 40))
            frame = Image.alpha_composite(frame, overlay)
            frames_finais.append(_compor_frame(
                frame, avatar_bytes, nome_limpo, layout_cfg, cor_acento, cor_anel,
                texto_titulo, tamanho_titulo_base, fonte_titulo, cor_titulo_rgb, tamanho_nome_base,
            ))

        dados = _salvar_gif_animado(frames_finais, duracoes)
        if len(dados) > TAMANHO_MAX_SAIDA_BYTES:
            print(f"⚠️ GIF de boas-vindas passou do limite de tamanho ({len(dados)} bytes) — usando estático.")
            return None
        return dados
    except Exception as e:
        print(f"⚠️ Erro ao gerar GIF animado de boas-vindas: {e}")
        return None


def _gerar_canvas_sync(nome, avatar_bytes, nome_servidor, total_membros, entrada,
                        fundo_bytes, layout, fonte_titulo, cor_titulo):
    """Todo o trabalho pesado (Pillow) roda aqui, de forma síncrona — chamado
    via run_in_executor pra não travar o event loop do bot enquanto processa
    (principalmente relevante agora que um GIF pode ter vários frames)."""
    cor_acento = AZUL_DISCORD if entrada else VERMELHO_SAIDA
    cor_anel   = AZUL_DISCORD if entrada else VERMELHO_SAIDA
    layout_cfg = LAYOUTS.get(layout) or LAYOUTS["classico"]
    cor_titulo_rgb = _hex_para_rgb(cor_titulo) if cor_titulo else BRANCO
    texto_titulo = "BEM-VINDO !!" if entrada else "ATÉ LOGO"
    tamanho_titulo_base = 56 if (layout == "classico" or layout is None) else 48
    tamanho_nome_base   = 36 if (layout == "classico" or layout is None) else 30
    nome_limpo = limpar_texto(nome)[:25]

    # ── Caminho animado: só tenta se tiver fundo customizado ─────────────────
    if fundo_bytes:
        dados_gif = _tentar_gerar_gif_animado(
            fundo_bytes, avatar_bytes, nome_limpo, layout_cfg, cor_acento, cor_anel,
            texto_titulo, tamanho_titulo_base, fonte_titulo, cor_titulo_rgb, tamanho_nome_base,
        )
        if dados_gif is not None:
            return dados_gif, "gif"

    # ── Caminho estático (sem fundo, fundo não-animado, ou fallback do GIF) ──
    img = Image.new("RGBA", (W, H), AZUL_ESCURO)
    if fundo_bytes:
        img = aplicar_fundo_customizado(img, fundo_bytes)
    else:
        desenhar_fundo_padrao(img, cor_acento)

    img = _compor_frame(img, avatar_bytes, nome_limpo, layout_cfg, cor_acento, cor_anel,
                         texto_titulo, tamanho_titulo_base, fonte_titulo, cor_titulo_rgb, tamanho_nome_base)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), "png"


async def gerar_boas_vindas_canvas(
    nome: str,
    avatar_bytes: bytes,
    nome_servidor: str,
    total_membros: int,
    entrada: bool = True,
    fundo_url: str = None,
    layout: str = None,
    fonte_titulo: str = None,
    cor_titulo: str = None,
):
    """Gera o cartão de boas-vindas/saída.

    Se o fundo configurado for um GIF animado (até 24 frames amostrados, até
    8MB de saída), o resultado TAMBÉM é um GIF animado de verdade — senão,
    cai numa imagem estática (PNG), como sempre foi.

    Retorna (io.BytesIO, extensao) — extensao é "gif" ou "png", pra quem
    chama saber qual nome de arquivo usar.
    """
    fundo_bytes = await _baixar_fundo(fundo_url)

    loop = asyncio.get_event_loop()
    dados, ext = await loop.run_in_executor(
        None, _gerar_canvas_sync,
        nome, avatar_bytes, nome_servidor, total_membros, entrada, fundo_bytes, layout, fonte_titulo, cor_titulo,
    )
    buf = io.BytesIO(dados)
    buf.seek(0)
    return buf, ext