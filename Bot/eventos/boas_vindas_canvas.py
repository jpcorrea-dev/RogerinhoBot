import io
import os
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta (mesma do perfil_canvas) ──────────────────────────────────────────
AZUL_ESCURO   = (10,  12,  28)
AZUL_DISCORD  = (88, 101, 242)
ROXO_VIBRANTE = (175,  70, 255)
DOURADO       = (255, 215,   0)
VERMELHO_SAIDA= (220,  50,  50)
BRANCO        = (255, 255, 255)
CINZA_TEXTO   = (150, 155, 180)
CINZA_CLARO   = (200, 205, 230)

W, H = 800, 300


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
        and not (0x2600  <= ord(c) <= 0x27BF)
        and not (0xFE00  <= ord(c) <= 0xFE0F)
    )


def desenhar_fundo(img, cor_acento):
    """Fundo escuro com luzes neon nos cantos, igual ao perfil."""
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, H], fill=AZUL_ESCURO)

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g    = ImageDraw.Draw(glow)
    # luz no canto superior direito
    g.ellipse([W - 300, -80, W + 80, 220], fill=(*cor_acento, 55))
    # luz no canto inferior esquerdo
    g.ellipse([-150, H - 180, 220, H + 80], fill=(*AZUL_DISCORD, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img.paste(glow, (0, 0), glow)

    # partículas
    import random
    rng = random.Random(7)
    for _ in range(30):
        x  = rng.randint(0, W)
        y  = rng.randint(0, H)
        sz = rng.choice([1, 2])
        al = rng.randint(15, 80)
        draw.ellipse([x, y, x + sz, y + sz], fill=(*BRANCO, al))


def criar_painel_glass(bg, x1, y1, x2, y2, raio=16, tint=(255, 255, 255, 10)):
    """Glassmorphism idêntico ao perfil_canvas."""
    shadow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [x1 + 4, y1 + 10, x2 + 4, y2 + 10], radius=raio, fill=(0, 0, 0, 70)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    bg.paste(shadow, (0, 0), shadow)

    regiao  = bg.crop((x1, y1, x2, y2))
    borrada = regiao.filter(ImageFilter.GaussianBlur(10)).convert("RGBA")
    vidro   = Image.new("RGBA", (x2 - x1, y2 - y1), tint)
    mask    = Image.new("L",    (x2 - x1, y2 - y1), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, x2 - x1, y2 - y1], radius=raio, fill=255)

    painel = Image.alpha_composite(borrada, vidro)

    borda = Image.new("RGBA", painel.size, (0, 0, 0, 0))
    ImageDraw.Draw(borda).rounded_rectangle(
        [1, 1, x2 - x1 - 2, y2 - y1 - 2], radius=raio,
        outline=(255, 255, 255, 35), width=1
    )
    painel = Image.alpha_composite(painel, borda)
    bg.paste(painel, (x1, y1), mask)


def desenhar_avatar(img, avatar_bytes, cx, cy, raio=80, cor_anel=AZUL_DISCORD):
    """Avatar circular com anel neon, igual ao perfil_canvas."""
    try:
        av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio * 2, raio * 2))
    except Exception:
        av = Image.new("RGBA", (raio * 2, raio * 2), (40, 40, 80, 255))

    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(
        [cx - raio - 8, cy - raio - 4, cx + raio + 8, cy + raio + 20],
        fill=(0, 0, 0, 100)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    img.paste(shadow, (0, 0), shadow)

    mask = Image.new("L", (raio * 2, raio * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio * 2, raio * 2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    esp  = 5
    ImageDraw.Draw(anel).ellipse(
        [cx - raio - esp, cy - raio - esp, cx + raio + esp, cy + raio + esp],
        outline=cor_anel, width=esp
    )
    img.paste(anel, (0, 0), anel)


def texto_sombra(draw, xy, texto, font, fill, anchor="la"):
    x, y = xy
    draw.text((x + 2, y + 2), texto, fill=(0, 0, 0, 160), font=font, anchor=anchor)
    draw.text((x, y), texto, fill=fill, font=font, anchor=anchor)


async def _resolver_url_imgur(url: str, session) -> str:
    """Tenta extrair a URL direta de imagem de uma URL de álbum do Imgur."""
    import re

    # Já é link direto
    if "i.imgur.com" in url:
        return url

    # Tenta extrair ID de imagem direta de URLs tipo imgur.com/XXXXX
    match_img = re.search(r'imgur\.com/(?!a/|gallery/)([A-Za-z0-9]+)$', url)
    if match_img:
        return f"https://i.imgur.com/{match_img.group(1)}.png"

    # Álbum: imgur.com/a/XXXXX — estratégia 1: API pública
    match = re.search(r'imgur\.com/(?:a|gallery)/([A-Za-z0-9]+)', url)
    if match:
        album_id = match.group(1)
        # Tenta API pública (sem auth)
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

        # Estratégia 2: scraping do HTML do álbum
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as r:
                if r.status == 200:
                    html = await r.text()
                    # Procura por link direto de imagem no HTML
                    match_link = re.search(r'"(https://i\.imgur\.com/[A-Za-z0-9]+\.[a-z]+)"', html)
                    if match_link:
                        return match_link.group(1)
        except Exception:
            pass

    return url


async def _baixar_fundo(url: str) -> bytes | None:
    """Baixa a imagem de fundo via URL, resolvendo álbuns do Imgur."""
    if not url:
        return None
    try:
        import aiohttp
        async with aiohttp.ClientSession() as s:
            url_resolvida = await _resolver_url_imgur(url, s)
            async with s.get(url_resolvida, timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status == 200:
                    ct = r.headers.get("Content-Type", "")
                    if "image" in ct:
                        return await r.read()
            # Se falhou com URL resolvida e é diferente da original, tenta original
            if url_resolvida != url:
                async with s.get(url, timeout=aiohttp.ClientTimeout(total=6)) as r:
                    if r.status == 200:
                        ct = r.headers.get("Content-Type", "")
                        if "image" in ct:
                            return await r.read()
    except Exception as e:
        print(f"[FUNDO] Erro ao baixar imagem de fundo: {e}")
    return None


def aplicar_fundo_customizado(img: Image.Image, fundo_bytes: bytes) -> Image.Image:
    """Substitui o fundo padrão pela imagem do usuário com overlay escuro."""
    try:
        fundo = Image.open(io.BytesIO(fundo_bytes)).convert("RGBA")
        fundo = fundo.resize((W, H), Image.LANCZOS)

        # Overlay escuro para manter legibilidade dos textos
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 155))
        fundo   = Image.alpha_composite(fundo, overlay)

        img.paste(fundo, (0, 0))
        return img
    except Exception:
        return img  # fallback para o fundo padrão se algo der errado


# ── Gerador principal ─────────────────────────────────────────────────────────

async def gerar_boas_vindas_canvas(
    nome: str,
    avatar_bytes: bytes,
    nome_servidor: str,
    total_membros: int,
    entrada: bool = True,
    fundo_url: str = None,
) -> io.BytesIO:

    cor_acento = AZUL_DISCORD if entrada else VERMELHO_SAIDA
    cor_anel   = AZUL_DISCORD if entrada else VERMELHO_SAIDA

    img  = Image.new("RGBA", (W, H), AZUL_ESCURO)

    # 1. Fundo — customizado ou padrão
    fundo_bytes = await _baixar_fundo(fundo_url)
    if fundo_bytes:
        img = aplicar_fundo_customizado(img, fundo_bytes)
    else:
        desenhar_fundo(img, cor_acento)

    # 2. Painel de vidro central (deixa 20px de margem em todos os lados)
    criar_painel_glass(img, 20, 20, W - 20, H - 20, raio=20)
    draw = ImageDraw.Draw(img)

    # 3. Avatar (lado esquerdo do painel)
    av_cx, av_cy = 130, H // 2
    desenhar_avatar(img, avatar_bytes, av_cx, av_cy, raio=80, cor_anel=cor_anel)
    draw = ImageDraw.Draw(img)

    # 4. Linha vertical separadora
    draw.line([(240, 50), (240, H - 50)], fill=(*BRANCO, 20), width=1)

    # 5. Textos lado direito
    f_tag    = carregar_fonte(22)
    f_nome   = carregar_fonte_nome(46)  # suporte a caracteres especiais
    f_sub    = carregar_fonte(24)
    f_rodape = carregar_fonte(19)

    texto_x = 270
    centro_y = H // 2

    # tag superior
    if entrada:
        tag_txt = "BEM-VINDO(A) AO SERVIDOR"
        tag_cor = (*AZUL_DISCORD, 220)
    else:
        tag_txt = "ATE LOGO"
        tag_cor = (*VERMELHO_SAIDA, 220)

    texto_sombra(draw, (texto_x, centro_y - 95), tag_txt, f_tag, tag_cor)

    # nome (limitado a 20 chars para não vazar)
    nome_limpo = limpar_texto(nome)[:20]
    texto_sombra(draw, (texto_x, centro_y - 55), nome_limpo, f_nome, BRANCO)

    # separador
    draw.line([(texto_x, centro_y + 15), (W - 40, centro_y + 15)], fill=(*cor_acento, 80), width=1)

    # servidor
    servidor_limpo = limpar_texto(nome_servidor)[:30]
    texto_sombra(draw, (texto_x, centro_y + 25), servidor_limpo, f_sub, CINZA_CLARO)

    # rodapé: só mostra na entrada
    if entrada:
        rodape = f"MEMBRO N  {total_membros}"
        texto_sombra(draw, (texto_x, centro_y + 65), rodape, f_rodape, CINZA_TEXTO)

    # 6. Borda sutil na imagem inteira
    ImageDraw.Draw(img).rounded_rectangle(
        [1, 1, W - 2, H - 2], radius=20, outline=(*cor_acento, 40), width=2
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
