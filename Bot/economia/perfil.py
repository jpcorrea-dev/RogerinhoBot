import discord
import time
from discord.ext import commands
import database
from i18n import t
from economia.moedas import get_ou_criar_carteira, get_ou_criar_perfil_servidor
from economia.perfil_canvas import gerar_perfil_canvas

def registrar(bot):

    @bot.command(name="perfil")
    async def perfil(ctx):
        if ctx.guild is None:
            await ctx.send("❌ Esse comando só funciona dentro de um servidor.")
            return

        usuario  = ctx.author
        user_id  = str(usuario.id)
        guild_id = str(ctx.guild.id)

        # Ranking
        ranking_rows = await database.db_select(
            "ranking", {"id_servidor": guild_id}, order="pontos.desc"
        )
        posicao = "-"
        pontos  = 0
        for i, row in enumerate(ranking_rows):
            if row["user_id"] == user_id:
                posicao = i + 1
                pontos  = row["pontos"]
                break

        # Carteira global (coins e partidas)
        carteira = await get_ou_criar_carteira(user_id, usuario.display_name)
        coins    = carteira.get("coins", 0)
        partidas = carteira.get("partidas_jogadas", 0)

        # Perfil do servidor (título e boost de pontos)
        perfil_sv    = await get_ou_criar_perfil_servidor(user_id, guild_id)
        titulo       = perfil_sv.get("titulo") or await t(guild_id, "perfil_sem_titulo")
        boost_expira = int(perfil_sv.get("boost_expira", 0))
        boost_valor  = perfil_sv.get("boost_valor", "")

        # Avatar
        avatar_bytes = await usuario.display_avatar.replace(size=256, format="png").read()

        # Gera o canvas
        buffer = await gerar_perfil_canvas(
            usuario_nome  = usuario.display_name,
            avatar_bytes  = avatar_bytes,
            posicao       = posicao,
            pontos        = pontos,
            coins         = coins,
            partidas      = partidas,
            titulo        = titulo,
            boost_expira  = boost_expira,
            boost_valor   = boost_valor,
        )

        await ctx.send(file=discord.File(fp=buffer, filename="perfil.png"))