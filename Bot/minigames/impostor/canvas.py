import io
import os
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

COORD_INOCENTES = [
    (175, 385), (450, 385), (732, 385), (998, 385),
    (173, 840), (451, 840), (732, 840), (1000, 840)
]

async def gerar_imagem_vitoria_final(jogadores_partida, impostor_obj, nome_arquivo):
    caminho_fundo = os.path.join(BASE_DIR, "img", nome_arquivo)
    caminho_fonte = os.path.join(BASE_DIR, "fontes", "BebasNeue-Regular.ttf")

    try:
        fundo = Image.open(caminho_fundo).convert("RGBA")
    except Exception as e:
        print(f"Erro ao abrir imagem: {e}")
        return None

    draw      = ImageDraw.Draw(fundo)
    tamanho_av = (160, 160)
    mask      = Image.new("L", tamanho_av, 0)
    ImageDraw.Draw(mask).ellipse((0, 0) + tamanho_av, fill=255)

    try:
        fonte_nome = ImageFont.truetype(caminho_fonte, 55)
        fonte_sub  = ImageFont.truetype(caminho_fonte, 35)
    except Exception as e:
        print(f"⚠️ Fonte BebasNeue não encontrada, usando padrão: {e}")
        fonte_nome = ImageFont.load_default()
        fonte_sub  = ImageFont.load_default()

    # Impostor sempre no slot 0 — layout das imagens já prevê isso
    outros     = [j for j in jogadores_partida if j.id != impostor_obj.id]
    ordem_final = [impostor_obj] + outros
    vitoria_inocentes = "INOCENTES" in nome_arquivo.upper()

    for i, jogador in enumerate(ordem_final):
        if i >= len(COORD_INOCENTES): break

        pos_x, pos_y = COORD_INOCENTES[i]
        eh_impostor  = (i == 0)

        avatar_bytes = await jogador.display_avatar.replace(size=256, format="png").read()
        avatar_img   = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize(tamanho_av)

        fundo.paste(avatar_img, (pos_x - tamanho_av[0]//2, pos_y - tamanho_av[1]//2), mask)
        draw.text((pos_x, pos_y+130), jogador.display_name.upper(), font=fonte_nome, fill="white", anchor="mm")

        if vitoria_inocentes:
            cor   = "#FF4500" if eh_impostor else "#00FF00"
            label = "IMPOSTOR" if eh_impostor else "INOCENTE"
        else:
            cor   = "#FF69B4" if eh_impostor else "#888888"
            label = "IMPOSTOR" if eh_impostor else "INOCENTE"

        draw.text((pos_x, pos_y+190), label, font=fonte_sub, fill=cor, anchor="mm")

    buffer = io.BytesIO()
    fundo.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
