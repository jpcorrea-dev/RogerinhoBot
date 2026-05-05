import discord
import aiohttp
import io
import os
from PIL import Image, ImageDraw, ImageFont
import database
from i18n import t

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

async def gerar_ranking_canvas(bot, dados_ranking):
    caminho_hall  = os.path.join(BASE_DIR, "img", "hall.png")
    caminho_fonte = os.path.join(BASE_DIR, "fontes", "Jersey10-Regular.ttf")
    try:
        base = Image.open(caminho_hall).convert("RGBA")
    except FileNotFoundError:
        base = Image.new("RGBA", (1000, 1500), (20, 20, 20, 255))
    draw = ImageDraw.Draw(base)
    try:
        fonte_nomes  = ImageFont.truetype(caminho_fonte, 55)
        fonte_pontos = ImageFont.truetype(caminho_fonte, 35)
    except Exception as e:
        print(f"⚠️ Fonte não encontrada: {e}")
        fonte_nomes  = ImageFont.load_default()
        fonte_pontos = ImageFont.load_default()

    async with aiohttp.ClientSession() as session:
        for i, row in enumerate(dados_ranking, start=1):
            user_id, nome, pontos = row["user_id"], row["nome"], row["pontos"]
            user = bot.get_user(int(user_id))
            if not user:
                try: user = await bot.fetch_user(int(user_id))
                except: user = None
            avatar_url = user.display_avatar.with_size(256).url if user else bot.user.display_avatar.url
            async with session.get(avatar_url) as resp:
                if resp.status == 200:
                    avatar = Image.open(io.BytesIO(await resp.read())).convert("RGBA")
                    if i <= 3:
                        tamanho = 140
                        avatar  = avatar.resize((tamanho, tamanho))
                        mask    = Image.new("L", (tamanho, tamanho), 0)
                        ImageDraw.Draw(mask).ellipse((0,0,tamanho,tamanho), fill=255)
                        avatar.putalpha(mask)
                        pos = {1:(428,127),2:(143,179),3:(715,230)}[i]
                        base.paste(avatar, pos, avatar)
                        centro_x   = pos[0] + tamanho//2
                        cor_pontos = {1:(255,215,0),2:(192,192,192),3:(205,127,50)}[i]
                        draw.text((centro_x,pos[1]+tamanho+75),  nome[:12],       fill=(255,255,255), font=fonte_nomes,  anchor="mm")
                        draw.text((centro_x,pos[1]+tamanho+130), f"{pontos} pts", fill=cor_pontos,    font=fonte_pontos, anchor="mm")
                    else:
                        posicoes = {4:(129,604),5:(136,710),6:(135,833),7:(137,955),8:(137,1077),9:(137,1200),10:(137,1322)}
                        tamanho  = 65
                        avatar   = avatar.resize((tamanho,tamanho))
                        mask     = Image.new("L",(tamanho,tamanho),0)
                        ImageDraw.Draw(mask).ellipse((0,0,tamanho,tamanho),fill=255)
                        avatar.putalpha(mask)
                        tamanho_borda = tamanho+4
                        borda = Image.new("RGBA",(tamanho_borda,tamanho_borda),(0,0,0,0))
                        ImageDraw.Draw(borda).ellipse((0,0,tamanho_borda,tamanho_borda),fill=(0,255,255))
                        borda.paste(avatar,(2,2),avatar)
                        coords = posicoes.get(i,(138,604))
                        base.paste(borda,coords,borda)
                        draw.text((230,coords[1]+8), nome[:15],       fill=(255,255,255), font=fonte_nomes)
                        draw.text((850,coords[1]+8), f"{pontos} pts", fill=(0,255,255),   font=fonte_pontos, anchor="ra")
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
                          description=await t(guild_id,"hall_desc"), color=0xFFD700)
    embed.set_image(url="attachment://hall.png")
    embed.set_footer(text=await t(guild_id,"hall_rodape"), icon_url=bot.user.display_avatar.url)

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
