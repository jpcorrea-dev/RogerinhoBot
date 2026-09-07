import discord
from discord.ext import commands
from datetime import date
import database
from i18n import t
from economia.moedas import adicionar_coins, atualizar_missao
from utils.emojis import emoji

MISSOES = [
    {"campo": "jogou_partida",  "nome_pt": "Jogar 1 partida do Impostor", "nome_en": "Play 1 Impostor game", "meta": 1,  "coins": 30, "emoji": ("gamer", "🎮")},
    {"campo": "usou_trabalhar", "nome_pt": "Usar r!trabalhar",            "nome_en": "Use r!trabalhar",      "meta": 1,  "coins": 20, "emoji": ("trabalhando", "💼")},
    {"campo": "minutos_voz",    "nome_pt": "Ficar 30 min em voz",         "nome_en": "Stay 30 min in voice", "meta": 30, "coins": 25, "emoji": ("sorriso", "🎙️")},
    {"campo": "pontos_dia",     "nome_pt": "Ganhar 10 pontos hoje",        "nome_en": "Earn 10 points today",  "meta": 10,  "coins": 35, "emoji": ("brilhando", "✨")},
]

def registrar(bot):

    @bot.command(name="missoes")
    async def missoes(ctx):
        if ctx.guild is None:
            await ctx.send("❌ Esse comando só funciona dentro de um servidor.")
            return

        user_id  = str(ctx.author.id)
        guild_id = str(ctx.guild.id)
        hoje     = str(date.today())

        config = await database.get_config(guild_id)
        idioma = config.get("idioma", "pt") if config else "pt"

        row = await database.get_missoes(user_id, guild_id)

        if not row or row.get("data") != hoje:
            await database.db_insert("missoes_progresso", {
                "user_id": user_id, "guild_id": guild_id, "data": hoje,
                "jogou_partida": False, "usou_trabalhar": False,
                "minutos_voz": 0, "pontos_dia": 0, "coins_recebidas": False
            }, upsert=True)
            row = await database.get_missoes(user_id, guild_id)

        embed = discord.Embed(
            title=f"{emoji('brilhando', '📋')} {await t(guild_id, 'missoes_titulo')}",
            color=0xF1C40F
        )

        coins_pendentes = 0
        for missao in MISSOES:
            campo     = missao["campo"]
            meta      = missao["meta"]
            nome      = missao["nome_pt"] if idioma == "pt" else missao["nome_en"]
            progresso = row.get(campo, 0)

            if isinstance(progresso, bool):
                progresso = 1 if progresso else 0

            concluida = progresso >= meta

            if concluida:
                status = emoji("confirmado", "✅")
                if not row.get("coins_recebidas"):
                    coins_pendentes += missao["coins"]
            else:
                status = f"{emoji('pensando', '⬜')} {progresso}/{meta}"

            embed.add_field(
                name=f"{emoji(*missao['emoji'])} {status} {nome}",
                value=f"Recompensa: **{missao['coins']} {emoji('joinha', '🪙')}**",
                inline=False
            )

        if coins_pendentes > 0 and not row.get("coins_recebidas"):
            # Recompensa vai para a carteira GLOBAL
            await adicionar_coins(user_id, coins_pendentes)
            await database.db_update("missoes_progresso",
                {"user_id": user_id, "guild_id": guild_id},
                {"coins_recebidas": True}
            )
            embed.description = f"{emoji('festa', '🎉')} Você recebeu **{coins_pendentes} Roger Coins** pelas missões concluídas!"

        embed.set_footer(text=await t(guild_id, "missoes_rodape"))
        await ctx.send(embed=embed)


async def verificar_missao_partida(user_id: str, guild_id: str):
    """Chamado quando o jogador termina uma partida do Impostor."""
    await atualizar_missao(user_id, guild_id, "jogou_partida", True)

async def verificar_missao_pontos(user_id: str, guild_id: str, pontos: int):
    """Chamado quando o jogador ganha pontos."""
    row = await database.get_missoes(user_id, guild_id)
    if row:
        atual = int(row.get("pontos_dia", 0))
        await database.db_update("missoes_progresso",
            {"user_id": user_id, "guild_id": guild_id},
            {"pontos_dia": atual + pontos}
        )