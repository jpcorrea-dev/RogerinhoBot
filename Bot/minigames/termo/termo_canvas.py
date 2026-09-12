import io
import os
from PIL import Image, ImageDraw, ImageFont
from config import VERSAO

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Cores ─────────────────────────────────────────────────────────────────────
COR_FUNDO        = (18,  18,  19)
COR_CELULA_VAZIA = (18,  18,  19)
COR_BORDA_VAZIA  = (58,  58,  60)
COR_BORDA_ATIVA  = (134, 134, 134)
COR_CINZA        = (58,  58,  60)    # letra não existe
COR_AMARELO      = (181, 159,  59)   # letra existe, lugar errado
COR_VERDE        = (83,  141,  78)   # letra no lugar certo
COR_FRENTE       = (255, 255, 255)   # texto das letras
COR_MARCA_AGUA   = (255, 255, 255, 30) # Branco bem sutil para a marca d'água

# ── Frame de animação ─────────────────────────────────────────────────────────
FRAMES_FLIP = [
    {"escala_y": 1.0,  "fase": "frente"},
    {"escala_y": 0.3,  "fase": "frente"},
    {"escala_y": 0.1,  "fase": "frente"},
    {"escala_y": 0.1,  "fase": "costas"},
    {"escala_y": 0.5,  "fase": "costas"},
    {"escala_y": 1.0,  "fase": "costas"},
]

def tamanho_celula(n_letras: int) -> int:
    if n_letras <= 5:  return 110
    if n_letras <= 7:  return 90
    return 75

def tamanho_fonte(n_letras: int) -> int:
    if n_letras <= 5:  return 90
    if n_letras <= 7:  return 74
    return 60

def calcular_dimensoes(n_letras: int, n_tentativas: int = 6):
    cel    = tamanho_celula(n_letras)
    gap    = 10
    pad    = 40
    largura = pad * 2 + n_letras * cel + (n_letras - 1) * gap
    # Removido o + 80 para eliminar o espaço vazio do rodapé
    altura  = pad * 2 + n_tentativas * cel + (n_tentativas - 1) * gap 
    return largura, altura, cel, gap, pad

def carregar_fonte(tamanho):

    caminho_fonte = os.path.join(BASE_DIR, "fontes", "DejaVuSans-Bold.ttf")
    
    try:
        return ImageFont.truetype(caminho_fonte, tamanho)
    except Exception as e:
        print(f"Erro ao carregar fonte local: {e}")
        # Caso falhe, tenta o caminho absoluto padrão do Linux (Discloud)
        try:
            return ImageFont.truetype("/home/user_discloud/Bot/fontes/DejaVuSans-Bold.ttf", tamanho)
        except:
            return ImageFont.load_default()

def cor_estado(estado: str):
    if estado == "verde":   return COR_VERDE,   COR_VERDE
    if estado == "amarelo": return COR_AMARELO,  COR_AMARELO
    if estado == "cinza":   return COR_CINZA,    COR_CINZA
    return COR_CELULA_VAZIA, COR_BORDA_VAZIA

def gerar_frame(
    tentativas: list,
    tentativa_atual: int,
    n_letras: int,
    palavra_digitando: str = "",
    flip_linha: int = -1,
    flip_col: int = -1,
    mensagem: str = "", 
) -> io.BytesIO:

    W, H, cel, gap, pad = calcular_dimensoes(n_letras)
    fonte = carregar_fonte(tamanho_fonte(n_letras))
    fonte_marca = carregar_fonte(14) # Fonte pequena para a marca d'água

    img  = Image.new("RGB", (W, H), COR_FUNDO)
    draw = ImageDraw.Draw(img)

    for linha in range(6):
        for col in range(n_letras):
            x1 = pad + col * (cel + gap)
            y1 = pad + linha * (cel + gap)
            x2 = x1 + cel
            y2 = y1 + cel

            # 1. Se a linha já passou (já foi respondida)
            if linha < len(tentativas):
                celula = tentativas[linha][col]
                letra  = celula["letra"].upper()
                estado = celula["estado"]
                
                # Se for a linha que está animando agora, só mostra a cor se a coluna já "virou"
                if linha == flip_linha:
                    if col <= flip_col:
                        cor_bg, cor_borda = cor_estado(estado)
                    else:
                        # Ainda não revelou essa letra na animação
                        letra = letra # mantém a letra
                        cor_bg = COR_CELULA_VAZIA
                        cor_borda = COR_BORDA_ATIVA
                else:
                    cor_bg, cor_borda = cor_estado(estado)

            # 2. Se é a linha que o usuário está digitando AGORA
            elif linha == tentativa_atual:
                letra  = palavra_digitando[col].upper() if col < len(palavra_digitando) else ""
                cor_bg = COR_CELULA_VAZIA
                cor_borda = COR_BORDA_ATIVA if col < len(palavra_digitando) else COR_BORDA_VAZIA
            
            # 3. Linhas vazias (futuras)
            else:
                letra     = ""
                cor_bg    = COR_CELULA_VAZIA
                cor_borda = COR_BORDA_VAZIA

            # Desenha a célula
            draw.rounded_rectangle([x1, y1, x2, y2], fill=cor_bg, outline=cor_borda, width=3, radius=5)

            if letra:
                cx = x1 + cel // 2
                cy = y1 + cel // 2
                draw.text((cx, cy), letra, fill=COR_FRENTE, font=fonte, anchor="mm")

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_overlay = ImageDraw.Draw(overlay)
    draw_overlay.text((W - 10, H - 10), f"ROGERINHO BOT {VERSAO}", fill=COR_MARCA_AGUA, font=fonte_marca, anchor="rs")
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

async def animar_revelacao(message, tentativas, linha_revelada, n_letras, tentativa_atual):
    import asyncio
    import discord

    # O Discord só aceita ~5 edições / 5s na mesma mensagem. Editar uma vez
    # por letra (como era antes) estourava esse limite em qualquer palavra
    # de 5+ letras e enchia o log do Discloud de warnings 429.
    #
    # Em vez de revelar letra por letra, agrupamos a revelação em no máximo
    # MAX_EDITS "saltos" de coluna, sempre terminando com a linha completa —
    # a animação fica um pouco mais "em blocos" em palavras grandes, mas o
    # visual de flip continua e some o rate limit.
    MAX_EDITS = 4
    passo = max(1, -(-n_letras // MAX_EDITS))  # divisão com arredondamento pra cima
    colunas = list(range(passo - 1, n_letras, passo))
    if colunas[-1] != n_letras - 1:
        colunas.append(n_letras - 1)

    for col in colunas:
        buf = gerar_frame(
            tentativas      = tentativas,
            tentativa_atual = tentativa_atual,
            n_letras        = n_letras,
            flip_linha      = linha_revelada,
            flip_col        = col,
        )
        arquivo = discord.File(fp=buf, filename="termo.png")
        try:
            await message.edit(attachments=[arquivo])
        except (discord.NotFound, discord.Forbidden):
            return False
        except discord.HTTPException:
            return False
        await asyncio.sleep(0.9)

    return True