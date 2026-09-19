import time
import discord
from discord.ext import tasks
from economia.moedas import atualizar_missao_voz


INTERVALO_FLUSH_MIN = 1
_sessoes_voz = {}


def _em_call_valida(state: discord.VoiceState, guild: discord.Guild) -> bool:
    if state is None or state.channel is None:
        return False
    if guild.afk_channel and state.channel.id == guild.afk_channel.id:
        return False
    return True


async def _flush_usuario(guild_id: str, user_id: str, agora: float):
    inicio = _sessoes_voz.get((guild_id, user_id))
    if inicio is None:
        return
    minutos = int((agora - inicio) // 60)
    if minutos > 0:
        try:
            await atualizar_missao_voz(user_id, guild_id, minutos)
        except Exception as e:
            print(f"[VOZ] Erro ao atualizar missão de voz: {e}")
        _sessoes_voz[(guild_id, user_id)] = inicio + minutos * 60


def registrar(bot):

    async def on_voice_state_update(member: discord.Member,
                                     before: discord.VoiceState,
                                     after: discord.VoiceState):
        if member.bot:
            return

        guild_id = str(member.guild.id)
        user_id  = str(member.id)
        chave    = (guild_id, user_id)
        agora    = time.time()

        estava_em_call = _em_call_valida(before, member.guild)
        esta_em_call   = _em_call_valida(after, member.guild)

        if not estava_em_call and esta_em_call:
            _sessoes_voz.setdefault(chave, agora)

        elif estava_em_call and not esta_em_call:
            await _flush_usuario(guild_id, user_id, agora)
            _sessoes_voz.pop(chave, None)


    @tasks.loop(minutes=INTERVALO_FLUSH_MIN)
    async def flush_voz():
        agora = time.time()
        for guild_id, user_id in list(_sessoes_voz.keys()):
            await _flush_usuario(guild_id, user_id, agora)

    async def popular_voz_atual(*_args):
        agora = time.time()
        for guild in bot.guilds:
            for canal in guild.voice_channels:
                if guild.afk_channel and canal.id == guild.afk_channel.id:
                    continue
                for membro in canal.members:
                    if membro.bot:
                        continue
                    _sessoes_voz.setdefault((str(guild.id), str(membro.id)), agora)

    bot.add_listener(on_voice_state_update, "on_voice_state_update")
    bot.add_listener(popular_voz_atual, "on_ready")
    bot.flush_voz = flush_voz
