import re
from config import IDS_GARTIC
import database
from i18n import t
from economia.hall import atualizar_hall_da_fama
from economia.moedas import adicionar_coins, COINS_MINIGAME, tem_boost_pontos
from economia.missoes import verificar_missao_pontos

async def calcular_pontos_com_boost(uid, guild_id, pontos_base):
    mult, alvo = await tem_boost_pontos(uid, guild_id)
    if mult > 1 and alvo in ("ambos", "pontos"):
        return pontos_base * mult
    return pontos_base

async def gartic_permitido(guild_id: str, canal_id: int) -> bool:
    """Verifica se o Gartic está ativo e se o canal é permitido."""
    config = await database.get_config(guild_id)
    if not config:
        return True  # sem config = comportamento padrão (ativo)

    # Se gartic_ativo for explicitamente False, bloqueia
    gartic_ativo = config.get("gartic_ativo")
    if gartic_ativo is False:
        return False

    # Se tiver canal configurado, só permite naquele canal
    gartic_canal = config.get("gartic_canal_id")
    if gartic_canal and int(gartic_canal) != int(canal_id):
        return False

    return True

def registrar(bot):

    @bot.event
    async def on_message(message):
        if message.author == bot.user: return
        await bot.process_commands(message)
        if message.author.id not in IDS_GARTIC: return

        guild_id = str(message.guild.id)

        # Verifica se Gartic está permitido nesse canal
        if not await gartic_permitido(guild_id, message.channel.id):
            return

        conteudo = ""
        if message.embeds:
            e = message.embeds[0]
            conteudo += (str(e.title)+" ") if e.title else ""
            conteudo += (str(e.description)+" ") if e.description else ""
            for field in e.fields:
                conteudo += str(field.name)+" "+str(field.value)+" "
        else:
            conteudo = message.content or ""

        conteudo_up  = conteudo.upper()
        conteudo_low = conteudo.lower()

        # GATILHO 1: MINIGAMES
        if any(x in conteudo_up for x in ["ADICIONE ESTE JOGO NO SEU SERVER","VENCEU","ADD THIS GAME","WON"]):
            async for msg_antiga in message.channel.history(limit=5):
                if msg_antiga.author.id in IDS_GARTIC and msg_antiga.embeds:
                    rows = await database.db_select("partidas_processadas",
                        {"mensagem_id": str(msg_antiga.id), "guild_id": guild_id})
                    if rows: return

                    e_antigo = msg_antiga.embeds[0]
                    texto    = ((str(e_antigo.title)+" ") if e_antigo.title else "") + \
                               ((str(e_antigo.description)+" ") if e_antigo.description else "")
                    for f in e_antigo.fields:
                        texto += str(f.name)+" "+str(f.value)+" "
                    texto = texto.lower()

                    lista = re.findall(r"<@!?(\d+)>\s*(?::|—|-|ganhou|venceu|won)?\s*(\d+)",
                                       texto, re.IGNORECASE)
                    if lista:
                        for uid, pts in lista:
                            membro = message.guild.get_member(int(uid))
                            nome_f = membro.display_name if membro else f"Jogador_{uid}"
                            rows_r = await database.db_select("ranking",
                                {"user_id": uid, "id_servidor": guild_id})
                            atual     = rows_r[0]["pontos"] if rows_r else 0
                            pts_final = await calcular_pontos_com_boost(uid, guild_id, int(pts))
                            await database.db_insert("ranking", {
                                "user_id": uid, "id_servidor": guild_id,
                                "nome": nome_f, "pontos": atual + pts_final
                            }, upsert=True)
                            await adicionar_coins(uid, COINS_MINIGAME, nome_f)
                            await verificar_missao_pontos(uid, guild_id, pts_final)

                        await database.db_insert("partidas_processadas",
                            {"mensagem_id": str(msg_antiga.id), "guild_id": guild_id}, upsert=True)
                        await atualizar_hall_da_fama(bot, message.guild)
                        await message.channel.send(await t(guild_id, "pontos_minigame"))
                        return

        # GATILHO 2: GARTIC DESENHO
        if any(x in conteudo_up for x in ["FIM DE JOGO","META FINAL","/RESTART","GAME OVER","FINAL GOAL"]):
            lista = re.findall(r"<@!?(\d+)>[^0-9]*(\d+)", conteudo_low)
            if lista:
                for uid, pts in lista:
                    membro = message.guild.get_member(int(uid))
                    nome_f = membro.display_name if membro else f"Jogador_{uid}"
                    rows_r = await database.db_select("ranking",
                        {"user_id": uid, "id_servidor": guild_id})
                    atual     = rows_r[0]["pontos"] if rows_r else 0
                    pts_final = await calcular_pontos_com_boost(uid, guild_id, int(pts))
                    await database.db_insert("ranking", {
                        "user_id": uid, "id_servidor": guild_id,
                        "nome": nome_f, "pontos": atual + pts_final
                    }, upsert=True)
                    await adicionar_coins(uid, guild_id, COINS_MINIGAME, nome_f)
                    await verificar_missao_pontos(uid, guild_id, pts_final)

                await atualizar_hall_da_fama(bot, message.guild)
                await message.channel.send(await t(guild_id, "pontos_gartic"))