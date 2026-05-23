"""
canvas.py — Renderiza a mesa de truco como imagem PNG
"""

import io
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CARTAS_DIR = os.path.join(BASE_DIR, "img", "cartas")

W, H = 1100, 780
CARTA_W      = 120
CARTA_H      = int(CARTA_W * (214 / 150))
CARTA_W_VIRA = 72
CARTA_H_VIRA = int(CARTA_W_VIRA * (214 / 150))

MESA_X1, MESA_Y1 = 220, 140
MESA_X2, MESA_Y2 = 880, 590
MESA_CX = (MESA_X1 + MESA_X2) // 2
MESA_CY = (MESA_Y1 + MESA_Y2) // 2

VIRA_CX = MESA_X1 + 52
VIRA_CY = MESA_Y1 + 70

SLOT_CARTA = {
    "cima":  (MESA_CX,        MESA_Y1 + 120),
    "baixo": (MESA_CX,        MESA_Y2 - 120),
    "esq":   (MESA_X1 + 130,  MESA_CY),
    "dir":   (MESA_X2 - 130,  MESA_CY),
}

AVATAR_R     = 48
AVATAR_R_VEZ = 53
AVATAR_POS   = {
    "cima":  (MESA_CX,      MESA_Y1 - 66),
    "baixo": (MESA_CX,      MESA_Y2 + 66),
    "esq":   (MESA_X1 - 90, MESA_CY),
    "dir":   (MESA_X2 + 90, MESA_CY),
}

NAIPE_SIMBOLO = {"paus": "\u2663", "espadas": "\u2660", "copas": "\u2665", "ouros": "\u2666"}


def carregar_fonte(tamanho):
    caminhos = [
        os.path.join(BASE_DIR, "fontes", "BebasNeue-Regular.ttf"),
        os.path.join(BASE_DIR, "fontes", "Jersey10-Regular.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in caminhos:
        try:
            return ImageFont.truetype(c, tamanho)
        except Exception:
            pass
    return ImageFont.load_default()


def limpar(texto):
    return "".join(c for c in str(texto) if ord(c) < 65536 and not (0x1F300 <= ord(c) <= 0x1FBFF))


def carregar_carta(valor, naipe, w=None, h=None):
    w = w or CARTA_W
    h = h or CARTA_H
    path = os.path.join(CARTAS_DIR, f"{valor}_{naipe}.png")
    try:
        return Image.open(path).convert("RGBA").resize((w, h), Image.LANCZOS)
    except Exception:
        img = Image.new("RGBA", (w, h), (252, 248, 235, 255))
        d = ImageDraw.Draw(img)
        cores = {"paus": (20,20,20), "espadas": (20,20,20), "copas": (200,20,20), "ouros": (200,20,20)}
        cor = cores.get(naipe, (80,80,80))
        sim = NAIPE_SIMBOLO.get(naipe, "?")
        d.rounded_rectangle([2,2,w-3,h-3], radius=6, outline=cor, width=2)
        d.text((8,5),  valor, fill=cor, font=carregar_fonte(int(w*0.16)))
        d.text((8,20), sim,   fill=cor, font=carregar_fonte(int(w*0.14)))
        d.text((w//2,h//2), sim, fill=(*cor,100), font=carregar_fonte(int(w*0.38)), anchor="mm")
        d.text((w-6,h-6), valor, fill=cor, font=carregar_fonte(int(w*0.16)), anchor="rb")
        return img


def colar_com_sombra(base, img_carta, cx, cy, w=None, h=None):
    w = w or CARTA_W
    h = h or CARTA_H
    s = Image.new("RGBA", (w+8, h+8), (0,0,0,0))
    ImageDraw.Draw(s).rectangle([0,0,w+7,h+7], fill=(0,0,0,40))
    s = s.filter(ImageFilter.GaussianBlur(4))
    base.paste(s, (cx-w//2+4, cy-h//2+4), s.split()[3])
    base.paste(img_carta, (cx-w//2, cy-h//2), img_carta.split()[3])


def gerar_fundo(modo_truco=False):
    img  = Image.new("RGBA", (W, H))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y/H
        draw.line([(0,y),(W,y)], fill=(int(18+7*t), int(30+12*t), int(18+7*t)))
    mw, mh = MESA_X2-MESA_X1, MESA_Y2-MESA_Y1
    sombra = Image.new("RGBA", (mw+30,mh+30), (0,0,0,0))
    ImageDraw.Draw(sombra).rounded_rectangle([0,0,mw+29,mh+29], radius=26, fill=(0,0,0,100))
    sb = sombra.filter(ImageFilter.GaussianBlur(10))
    img.paste(sb, (MESA_X1-15,MESA_Y1-15), sb.split()[3])
    borda = Image.new("RGBA", (mw+16,mh+16), (0,0,0,0))
    ImageDraw.Draw(borda).rounded_rectangle([0,0,mw+15,mh+15], radius=22, fill=(62,36,12,255))
    img.paste(borda, (MESA_X1-8,MESA_Y1-8), borda.split()[3])
    mesa = Image.new("RGBA", (mw,mh), (0,0,0,0))
    for y in range(mh):
        for x in range(mw):
            dx=(x-mw/2)/(mw/2); dy=(y-mh/2)/(mh/2)
            d=min(1.0,(dx**2+dy**2)**0.5)
            if modo_truco:
                mesa.putpixel((x,y),(int(80-20*d), int(55-15*d), int(10-5*d), 255))
            else:
                mesa.putpixel((x,y),(int(22-7*d),int(105-28*d),int(22-7*d),255))
    mask = Image.new("L",(mw,mh),0)
    ImageDraw.Draw(mask).rounded_rectangle([0,0,mw-1,mh-1], radius=14, fill=255)
    mesa.putalpha(mask)
    img.paste(mesa, (MESA_X1,MESA_Y1), mesa.split()[3])
    cor_linha = (180, 150, 40, 120) if modo_truco else (40,120,40,90)
    ImageDraw.Draw(img).rounded_rectangle(
        [MESA_X1+12,MESA_Y1+12,MESA_X2-12,MESA_Y2-12],
        radius=8, outline=cor_linha, width=1)
    return img


def desenhar_placar(img, pontos, duplas):
    WP, HP = 250, 118
    plac = Image.new("RGBA", (WP,HP), (0,0,0,0))
    pd   = ImageDraw.Draw(plac)
    pd.rounded_rectangle([0,0,WP-1,HP-1], radius=12, fill=(8,8,8,230))
    pd.rounded_rectangle([0,0,WP-1,HP-1], radius=12, outline=(80,70,30,255), width=2)
    pd.rounded_rectangle([3,3,WP-4,HP-4], radius=10, outline=(50,45,20,180), width=1)
    pd.text((WP//2,16), "PLACAR", fill=(200,195,160), font=carregar_fonte(17), anchor="mm")
    for lx in [20, WP-20]:
        pd.polygon([(lx,11),(lx+5,16),(lx,21),(lx-5,16)], fill=(180,160,60,255))
    pd.line([(12,HP//2),(WP-12,HP//2)], fill=(50,45,20,200), width=1)
    nome_d0 = limpar(", ".join(j.display_name[:10] for j in duplas[0]))
    nome_d1 = limpar(", ".join(j.display_name[:10] for j in duplas[1]))
    pd.text((16,28),      nome_d0[:22], fill=(90,210,90),  font=carregar_fonte(21))
    pd.text((WP-14,28),   f"{pontos[0]:02d}", fill=(80,240,80),  font=carregar_fonte(38), anchor="ra")
    pd.text((16,HP//2+8), nome_d1[:22], fill=(210,90,90),  font=carregar_fonte(21))
    pd.text((WP-14,HP//2+8), f"{pontos[1]:02d}", fill=(240,80,80), font=carregar_fonte(38), anchor="ra")
    img.paste(plac, (14,14), plac.split()[3])


def desenhar_tipo(img, tipo):
    label  = "PAULISTA" if tipo == "paulista" else "MINEIRO"
    emoji  = "🟡" if tipo == "paulista" else "🔵"
    cor_borda = (200, 170, 40, 255) if tipo == "paulista" else (60, 120, 220, 255)
    cor_txt   = (230, 200, 60)      if tipo == "paulista" else (100, 160, 255)

    WB, HB = 140, 24
    badge  = Image.new("RGBA", (WB, HB), (0,0,0,0))
    bd     = ImageDraw.Draw(badge)
    bd.rounded_rectangle([0,0,WB-1,HB-1], radius=6, fill=(8,8,8,210), outline=cor_borda, width=1)
    bd.text((WB//2, HB//2), label, fill=cor_txt, font=carregar_fonte(13), anchor="mm")
    img.paste(badge, (14, 14+118+6), badge.split()[3])


def desenhar_vale(img, truco_valor):
    WV, HV = 130, 70
    vale = Image.new("RGBA", (WV,HV), (0,0,0,0))
    vd   = ImageDraw.Draw(vale)
    vd.rounded_rectangle([0,0,WV-1,HV-1], radius=10, fill=(8,8,8,220))
    vd.rounded_rectangle([0,0,WV-1,HV-1], radius=10, outline=(150,130,40,255), width=2)
    vd.rounded_rectangle([3,3,WV-4,HV-4], radius=8,  outline=(80,70,20,150),  width=1)
    vd.text((WV//2,18), "VALE", fill=(180,175,140), font=carregar_fonte(17), anchor="mm")
    vd.text((WV//2,50), f"{truco_valor} PT{'S' if truco_valor > 1 else ''}",
            fill=(230,210,70), font=carregar_fonte(28), anchor="mm")
    img.paste(vale, (W-WV-14,14), vale.split()[3])


def desenhar_stats(img, stats):
    if not stats:
        return
    FONT_S = 13
    PAD    = 9
    LINE   = 17
    WS     = 270
    HS     = PAD*2 + 16 + LINE*len(stats)
    sy     = H - HS - 14

    st  = Image.new("RGBA", (WS,HS), (0,0,0,0))
    std = ImageDraw.Draw(st)
    std.rounded_rectangle([0,0,WS-1,HS-1], radius=10, fill=(8,8,8,215))
    std.rounded_rectangle([0,0,WS-1,HS-1], radius=10, outline=(60,60,60,160), width=1)
    std.text((PAD,PAD), "ESTATISTICAS", fill=(110,110,110), font=carregar_fonte(12))
    for i, (linha, tipo) in enumerate(stats):
        cor = (90,240,110) if tipo=="vencedor" else (255,210,80) if tipo=="mao" else (185,185,185)
        std.text((PAD, PAD+16+LINE*i), limpar(linha)[:44], fill=cor, font=carregar_fonte(FONT_S))
    img.paste(st, (14,sy), st.split()[3])


def desenhar_avatar(base, avatar_bytes, cx, cy, raio, nome, eh_vez=False,
                    cor_dupla=(100,180,255), slot="baixo"):
    try:
        av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio*2,raio*2), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (raio*2,raio*2), (80,80,80,255))

    cor_anel  = (50,220,50) if eh_vez else cor_dupla
    espessura = 5 if eh_vez else 3

    if eh_vez:
        gr   = raio + 14
        glow = Image.new("RGBA", (gr*2+20,gr*2+20), (0,0,0,0))
        gd   = ImageDraw.Draw(glow)
        for i in range(10,0,-2):
            gd.ellipse([10-i,10-i,gr*2+10+i,gr*2+10+i],
                       outline=(50,220,50,int(18*i/10)), width=1)
        gb = glow.filter(ImageFilter.GaussianBlur(5))
        base.paste(gb, (cx-gr-10,cy-gr-10), gb.split()[3])

    ar   = raio + espessura
    anel = Image.new("RGBA", (ar*2,ar*2), (0,0,0,0))
    ImageDraw.Draw(anel).ellipse([0,0,ar*2-1,ar*2-1], outline=(*cor_anel,255), width=espessura)
    base.paste(anel, (cx-ar,cy-ar), anel)

    mask = Image.new("L", (raio*2,raio*2), 0)
    ImageDraw.Draw(mask).ellipse([0,0,raio*2-1,raio*2-1], fill=255)
    av.putalpha(mask)
    base.paste(av, (cx-raio,cy-raio), av)

    draw = ImageDraw.Draw(base)
    nome_limpo = limpar(nome[:16])
    if slot == "cima":
        draw.text((cx+raio+14, cy), nome_limpo, fill=(220,220,220), font=carregar_fonte(20), anchor="lm")
    else:
        draw.text((cx, cy+raio+16), nome_limpo, fill=(220,220,220), font=carregar_fonte(20), anchor="mt")


async def gerar_mesa(estado, stats=None) -> io.BytesIO:
    from minigames.truco.baralho import forca_carta as fc

    modo_truco = estado.truco_valor > (1 if estado.tipo == 'paulista' else 2)
    img = gerar_fundo(modo_truco=modo_truco)

    if estado.formato == "1x1":
        slot_jogador = {"cima": estado.jogadores[0], "baixo": estado.jogadores[1]}
    else:
        slot_jogador = {
            "cima":  estado.jogadores[0], "baixo": estado.jogadores[1],
            "esq":   estado.jogadores[2], "dir":   estado.jogadores[3],
        }

    jogador_da_vez = estado.jogador_da_vez()
    cor_dupla      = [(100,180,255), (255,140,140)]

    for slot, player in slot_jogador.items():
        cx, cy  = AVATAR_POS[slot]
        eh_vez  = (player == jogador_da_vez)
        di      = estado.dupla_do(player)
        raio    = AVATAR_R_VEZ if eh_vez else AVATAR_R
        try:
            av_bytes = await player.display_avatar.replace(size=128, format="png").read()
        except Exception:
            av_bytes = b""
        desenhar_avatar(img, av_bytes, cx, cy, raio, player.display_name,
                        eh_vez=eh_vez, cor_dupla=cor_dupla[di], slot=slot)

    draw = ImageDraw.Draw(img)

    if estado.tipo == "paulista" and estado.vira:
        vi = carregar_carta(estado.vira[0], estado.vira[1], CARTA_W_VIRA, CARTA_H_VIRA)
        colar_com_sombra(img, vi, VIRA_CX, VIRA_CY, CARTA_W_VIRA, CARTA_H_VIRA)
        draw = ImageDraw.Draw(img)
        draw.text((VIRA_CX, VIRA_CY-CARTA_H_VIRA//2-14), "VIRA",
                  fill=(215,210,65), font=carregar_fonte(17), anchor="mm")

    forca_max, pid_melhor = -1, None
    for pid, carta in estado.cartas_mesa.items():
        f = fc(carta, estado.tipo, estado.vira)
        if f > forca_max:
            forca_max, pid_melhor = f, pid

    for slot, player in slot_jogador.items():
        pid = str(player.id)
        if pid in estado.cartas_mesa:
            carta = estado.cartas_mesa[pid]
            ci    = carregar_carta(carta[0], carta[1])
            cx, cy = SLOT_CARTA[slot]
            colar_com_sombra(img, ci, cx, cy)
            if estado.todos_jogaram() and pid == pid_melhor:
                draw = ImageDraw.Draw(img)
                for e in range(5):
                    draw.rectangle(
                        [cx-CARTA_W//2-4-e, cy-CARTA_H//2-4-e,
                         cx+CARTA_W//2+4+e, cy+CARTA_H//2+4+e],
                        outline=(255,215,0,int(210-e*35)), width=1)

    if estado.truco_pedido:
        proximo = {1:3, 3:6, 6:9, 9:12}.get(estado.truco_valor, 12)
        draw = ImageDraw.Draw(img)
        draw.text((MESA_CX, MESA_Y1-30), f"TRUCO! Valera {proximo} pts",
                  fill=(255,80,80), font=carregar_fonte(30), anchor="mm")

    desenhar_placar(img, estado.pontos, estado.duplas)
    desenhar_tipo(img, estado.tipo)
    desenhar_vale(img, estado.truco_valor)
    if stats:
        desenhar_stats(img, stats)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


def gerar_imagem_mao(cartas: list) -> io.BytesIO:
    PAD   = 20
    GAP   = 16
    NUM_H = 30
    n     = len(cartas)
    W_MAO = PAD*2 + CARTA_W*n + GAP*(n-1)
    H_MAO = PAD*2 + NUM_H + CARTA_H + 10

    img  = Image.new("RGBA", (W_MAO,H_MAO), (25,25,25,255))
    draw = ImageDraw.Draw(img)
    font = carregar_fonte(24)

    for i, carta in enumerate(cartas):
        x = PAD + i*(CARTA_W+GAP)
        draw.text((x+CARTA_W//2, PAD//2+NUM_H//2), f"Carta {i+1}",
                  fill=(220,220,100), font=font, anchor="mm")
        ci = carregar_carta(carta[0], carta[1])
        img.paste(ci, (x, PAD+NUM_H), ci.split()[3])

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def montar_stats_rodada(estado, historico_maos, parcial=False, vencedor_rodada=None) -> list:
    """
    Monta a lista de stats para exibir no canvas ao fim da rodada.
    historico_maos: lista de dicts {'carta_forte': (pid, carta), 'vencedor': dupla_idx}
    """
    stats = []
    for i, mao in enumerate(historico_maos):
        pid_forte, carta_forte = mao["carta_forte"]
        jogador_forte = next((j for j in estado.jogadores if str(j.id)==pid_forte), None)
        sim = NAIPE_SIMBOLO.get(carta_forte[1], "")
        nome_forte = jogador_forte.display_name if jogador_forte else "?"
        stats.append((f"Carta forte: {carta_forte[0]}{sim} ({nome_forte})", "normal"))
        if mao["vencedor"] is not None:
            dupla_v = estado.duplas[mao["vencedor"]]
            nome_v  = " & ".join(j.display_name for j in dupla_v)
            stats.append((f"Mao {i+1} vencida por {nome_v}", "mao"))
        else:
            stats.append((f"Mao {i+1} empatada", "mao"))
            
    if not parcial and vencedor_rodada is not None:
        nome_venc = " & ".join(j.display_name for j in estado.duplas[vencedor_rodada])
        stats.append((f"Vencedor: {nome_venc}  +{estado.truco_valor}pt", "vencedor"))
    return stats