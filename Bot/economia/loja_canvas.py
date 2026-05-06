import io
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SKINS_CACHE = {} 

def carregar_skins_essenciais():
    skins_para_cache = [
        "loja-pt.png", "loja-pt-CatKawaii.png", "loja-pt-Cyberpunk.png",
        "loja-pt-Praia.png", "loja-pt-Gotico.png", "loja-pt-Arcade.png",
        "loja-en.png", "loja-en-CatKawaii.png", "loja-en-Cyberpunk.png",
        "loja-en-Praia.png", "loja-en-Gotico.png", "loja-en-Arcade.png"
    ]
    
    for nome_arquivo in skins_para_cache:
        pasta = "loja-pt-skin" if "pt" in nome_arquivo else "loja-en-skin"
        caminho = os.path.join(BASE_DIR, "img", pasta, nome_arquivo)
        
        if os.path.exists(caminho):
            try:
                SKINS_CACHE[nome_arquivo] = Image.open(caminho).convert("RGBA")
                print(f"✅ Skin cacheada: {nome_arquivo}")
            except Exception as e:
                print(f"❌ Erro ao abrir {nome_arquivo}: {e}")


SLOT_X1    = 145
SLOT_X2    = 900
ICONE_X1   = 180
ICONE_X2   = 288
TEXTO_X1   = 370
TEXTO_X2   = 892
SLOT_Y_INI = 593
SLOT_H     = 185
SLOTS_POR_PAGINA = 6

COR_NOME   = (255, 255, 255)
COR_DESC   = (255, 255, 255)
COR_PRECO  = (255, 215, 0)
COR_VAZIO  = (120, 120, 120)

ICONES = {
    "cargo":  "cargo.png",
    "titulo": "titulo.png",
    "anuncio": "mega-fone.png"
}

def formatar_preco(preco: int) -> str:
    """Formata o preço de forma compacta: 1200 -> 1.2k, 10000 -> 10k"""
    if preco >= 1000000:
        v = preco / 1000000
        return f"{v:.1f}M".replace(".0M", "M")
    if preco >= 1000:
        v = preco / 1000
        return f"{v:.1f}k".replace(".0k", "k")
    return str(preco)

def desenhar_caixinha_preco(draw, img, x_direita, y_centro, preco: int, fonte_preco):
    """
    Desenha a caixinha amarela estilo neon com ícone de moeda e preço.
    x_direita: borda direita onde a caixinha termina
    y_centro: centro vertical do slot
    """
    from PIL import Image as PILImage, ImageDraw as PILDraw, ImageFilter

    preco_txt = formatar_preco(preco)
    
    # Dimensões da caixinha
    pad_h    = 14   # padding horizontal interno
    pad_v    = 10   # padding vertical interno
    icone_r  = 16   # raio do círculo do ícone
    gap      = 8    # gap entre ícone e texto
    
    # Mede largura do texto
    bbox = draw.textbbox((0, 0), preco_txt, font=fonte_preco)
    txt_w = bbox[2] - bbox[0]
    txt_h = bbox[3] - bbox[1]
    
    caixa_h = txt_h + pad_v * 2
    caixa_w = pad_h + icone_r*2 + gap + txt_w + pad_h
    
    x1 = x_direita - caixa_w
    y1 = y_centro - caixa_h // 2
    x2 = x_direita
    y2 = y_centro + caixa_h // 2
    raio = 10

    # ── Glow amarelo atrás da caixa ──────────────────────────────────────────
    glow_layer = PILImage.new("RGBA", img.size, (0, 0, 0, 0))
    gd = PILDraw.Draw(glow_layer)
    for espessura in range(12, 0, -2):
        alpha = int(18 * (espessura / 12))
        gd.rounded_rectangle(
            [x1 - espessura, y1 - espessura, x2 + espessura, y2 + espessura],
            radius=raio + espessura,
            fill=(255, 200, 0, alpha)
        )
    glow_blur = glow_layer.filter(ImageFilter.GaussianBlur(6))
    img.paste(PILImage.alpha_composite(PILImage.new("RGBA", img.size, (0,0,0,0)), glow_blur), mask=glow_blur.split()[3])

    # ── Fundo da caixa ────────────────────────────────────────────────────────
    overlay = PILImage.new("RGBA", img.size, (0, 0, 0, 0))
    od = PILDraw.Draw(overlay)
    od.rounded_rectangle([x1, y1, x2, y2], radius=raio, fill=(30, 22, 0, 230))
    img.paste(PILImage.alpha_composite(PILImage.new("RGBA", img.size, (0,0,0,0)), overlay), mask=overlay.split()[3])

    # ── Borda neon amarela ────────────────────────────────────────────────────
    draw.rounded_rectangle([x1, y1, x2, y2], radius=raio, outline=(255, 200, 0, 255), width=2)
    # Borda interna mais clara para efeito neon duplo
    draw.rounded_rectangle([x1+1, y1+1, x2-1, y2-1], radius=raio-1, outline=(255, 240, 100, 80), width=1)

    # ── Círculo do ícone de moeda ─────────────────────────────────────────────
    cx_icone = x1 + pad_h + icone_r
    cy_icone = y_centro
    # Círculo amarelo
    draw.ellipse(
        [cx_icone - icone_r, cy_icone - icone_r, cx_icone + icone_r, cy_icone + icone_r],
        fill=(255, 185, 0), outline=(255, 220, 80), width=2
    )
    # Símbolo $ centralizado
    fonte_s = fonte_preco  # reutiliza a fonte
    draw.text((cx_icone, cy_icone), "$", fill=(80, 50, 0), font=fonte_s, anchor="mm")

    # ── Texto do preço ────────────────────────────────────────────────────────
    tx = cx_icone + icone_r + gap
    ty = y_centro
    draw.text((tx, ty), preco_txt, fill=(255, 220, 60), font=fonte_preco, anchor="lm")

def limpar_texto(texto: str) -> str:
    return ''.join(
        c for c in texto
        if ord(c) < 65536 and not (0x1F300 <= ord(c) <= 0x1FBFF)
        and not (0x2600 <= ord(c) <= 0x27BF)
        and not (0xFE00 <= ord(c) <= 0xFE0F)
    )

def carregar_fonte(tamanho):
    caminhos = [
        os.path.join(BASE_DIR, "fontes", "BebasNeue-Regular.ttf"),
        os.path.join(BASE_DIR, "fontes", "Jersey10-Regular.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for caminho in caminhos:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except Exception:
            continue
    return ImageFont.load_default()

def carregar_icone(tipo: str, tamanho: tuple, valor: str = ""):
    if tipo == "boost":
        cor = "roxo"
        if valor and ";" in valor:
            cor = valor.split(";")[1]
        nome_arquivo = f"boost-{cor}.png"
    else:
        nome_arquivo = ICONES.get(tipo, "")

    caminho = os.path.join(BASE_DIR, "img", "loja", nome_arquivo)
    try:
        icone = Image.open(caminho).convert("RGBA")
        icone = icone.resize(tamanho, Image.LANCZOS)
        return icone
    except Exception:
        fallback = Image.new("RGBA", tamanho, (60, 60, 80, 200))
        return fallback


async def gerar_loja_canvas(itens, pagina, total_paginas, idioma, skin_pt, skin_en):
    if idioma == "pt":
        nome_fundo = skin_pt if skin_pt else "loja-pt.png"
    else:
        nome_fundo = skin_en if skin_en else "loja-en.png"

    if nome_fundo in SKINS_CACHE:
        fundo = SKINS_CACHE[nome_fundo].copy()
    else:
        pasta_skin = f"loja-{idioma}-skin"
        caminho_fundo = os.path.join(BASE_DIR, "img", pasta_skin, nome_fundo)
        try:
            fundo = Image.open(caminho_fundo).convert("RGBA")
        except Exception:
            fundo = Image.new("RGBA", (1080, 1709), (30, 30, 30, 255))

    draw = ImageDraw.Draw(fundo)

    fonte_nome  = carregar_fonte(34)
    fonte_desc  = carregar_fonte(22)
    fonte_preco = carregar_fonte(28)

    icone_w       = ICONE_X2 - ICONE_X1 - 30
    icone_h       = SLOT_H - 50
    icone_tamanho = (icone_w, icone_h)

    inicio       = pagina * SLOTS_POR_PAGINA
    itens_pagina = itens[inicio:inicio + SLOTS_POR_PAGINA]

    for i in range(SLOTS_POR_PAGINA):
        y1       = SLOT_Y_INI + i * SLOT_H
        y_centro = y1 + SLOT_H // 2

        if i < len(itens_pagina):
            item = itens_pagina[i]
            tipo = item.get("tipo", "titulo")
            valor = item.get("valor", "")

            icone   = carregar_icone(tipo, icone_tamanho, valor)
            icone_x = ICONE_X1 + 80
            icone_y = y1 + 4
            fundo.paste(icone, (icone_x, icone_y), icone)

            nome = limpar_texto(item.get("nome", "")[:20])
            draw.text(
                (TEXTO_X1 + 10, y1 + 20),
                nome,
                fill=COR_NOME,
                font=fonte_nome
            )

            desc = limpar_texto(item.get("descricao", "")[:35])
            draw.text(
                (TEXTO_X1 + 10, y1 + 65),
                desc,
                fill=COR_DESC,
                font=fonte_desc
            )

            preco   = item.get("preco", 0)
            duracao = item.get("duracao_h")
            # Caixinha de preço no canto inferior direito do slot
            preco_x_direita = SLOT_X2 - 90
            preco_y_centro  = y1 + SLOT_H - 125
            desenhar_caixinha_preco(draw, fundo, preco_x_direita, preco_y_centro, preco, fonte_preco)
            # Duração abaixo da caixinha se existir
            if duracao:
                draw.text(
                    (SLOT_X2 - 90, y1 + SLOT_H - 94),
                    f"{duracao}h",
                    fill=(180, 160, 80),
                    font=carregar_fonte(18),
                    anchor="rm"
                )
        else:
            draw.text(
                (SLOT_X1 + (SLOT_X2 - SLOT_X1) // 2, y_centro),
                "—",
                fill=COR_VAZIO,
                font=fonte_nome,
                anchor="mm"
            )

    if total_paginas > 1:
        pagina_txt = f"{pagina + 1} / {total_paginas}"
        draw.text(
            (fundo.width // 2, fundo.height - 40),
            pagina_txt,
            fill=(255, 215, 0),
            font=fonte_preco,
            anchor="mm"
        )

    COR_CONTAINER_DISCORD = (43, 45, 49) 

    fundo_solido = Image.new("RGB", fundo.size, COR_CONTAINER_DISCORD)
    fundo_solido.paste(fundo, (0, 0), fundo)

    largura_original, altura_original = fundo_solido.size
    nova_altura = 1000
    nova_largura = int((nova_altura / altura_original) * largura_original)

    fundo_final = fundo_solido.resize((nova_largura, nova_altura), Image.LANCZOS)

    buffer = io.BytesIO()
    fundo_final.save(buffer, format="JPEG", quality=85)
    buffer.seek(0)
    
    return buffer