"""
Rastreamento de tempo em canal de voz.

Antes disso não existia NENHUM código chamando `atualizar_missao_voz`
(economia/moedas.py) — a missão "Ficar 30 min em voz" nunca contava,
mesmo com `intents.voice_states` ligado. Este módulo fecha essa lacuna
com uma task periódica: a cada INTERVALO_MIN minutos, olha quem está
em call em cada servidor e credita esses minutos.

Abordagem por "varredura periódica" (em vez de guardar timestamp de
entrada/saída em on_voice_state_update) foi escolhida de propósito:
sobrevive a reinícios/deploys do bot sem perder progresso e sem
precisar persistir estado extra.
"""

from discord.ext import tasks
from economia.moedas import atualizar_missao_voz

INTERVALO_MIN = 5  # a cada quantos minutos os presentes em call recebem crédito


def registrar_task(bot):

    @tasks.loop(minutes=INTERVALO_MIN)
    async def checar_voz():
        for guild in bot.guilds:
            afk_id = guild.afk_channel.id if guild.afk_channel else None

            for canal in guild.voice_channels:
                if afk_id and canal.id == afk_id:
                    continue

                for membro in canal.members:
                    if membro.bot:
                        continue
                    try:
                        await atualizar_missao_voz(str(membro.id), str(guild.id), INTERVALO_MIN)
                    except Exception as e:
                        print(f"❌ Erro checar_voz ({membro.id}@{guild.id}): {e}")

    @checar_voz.before_loop
    async def before():
        await bot.wait_until_ready()

    bot.checar_voz = checar_voz
    return checar_voz
