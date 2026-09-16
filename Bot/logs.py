import discord
import database
from utils.visual import cores

CORES = {"erro": cores.ERRO, "aviso": cores.AVISO, "info": cores.INFO}


async def logar_evento(bot, guild_id: str, titulo: str, descricao: str, nivel: str = "erro"):
    """
    Envia um evento/erro para o canal de logs configurado pelo servidor
    (`config_canais.canal_logs`). Se o servidor não configurou nenhum canal,
    não faz nada — silencioso, sem spam pra quem não quer.

    nivel: 'erro' (vermelho), 'aviso' (amarelo) ou 'info' (azul).
    Nunca deve levantar exceção — uma falha ao logar não pode derrubar o
    fluxo principal que a chamou.
    """
    try:
        config = await database.get_config(guild_id)
        if not config:
            return
        canal_id = config.get("canal_logs")
        if not canal_id:
            return
        canal = bot.get_channel(int(canal_id))
        if not canal:
            return
        embed = discord.Embed(title=titulo, description=descricao, color=CORES.get(nivel, CORES["erro"]))
        await canal.send(embed=embed)
    except Exception as e:
        print(f"[LOGS] Falha ao enviar log pro canal configurado (guild {guild_id}): {e}")
