from discord.ext import commands
import database
from i18n import t
from economia.hall import atualizar_hall_da_fama
from economia.missoes import verificar_missao_pontos
from economia.premium import verificar_premium

def registrar(bot):

    @bot.command(name="set-ranking")
    @commands.has_permissions(administrator=True)
    async def set_ranking(ctx):
        guild_id = str(ctx.guild.id)
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "canal_ranking": ctx.channel.id}, upsert=True)
        await ctx.send((await t(guild_id, "rank_config_ok")).format(mencao=ctx.channel.mention))
        await atualizar_hall_da_fama(bot, ctx.guild)

    @bot.command(name="set-pts")
    @commands.has_permissions(administrator=True)
    async def ajustar_pontos(ctx, membro: commands.MemberConverter, quantidade: int):
        guild_id = str(ctx.guild.id)
        if not await verificar_premium(guild_id):
            await ctx.send("👑 Este comando é exclusivo do **Rogerinho Pro**!\nVeja os planos em: https://rogerinho-bot.vercel.app/#precos")
            return
        user_id = str(membro.id)
        nome    = membro.display_name
        rows    = await database.db_select("ranking", {"user_id": user_id, "id_servidor": guild_id})
        atual   = rows[0]["pontos"] if rows else 0
        await database.db_insert("ranking",
            {"user_id": user_id, "id_servidor": guild_id, "nome": nome, "pontos": atual + quantidade},
            upsert=True)
        sinal = "+" if quantidade > 0 else ""
        await ctx.send((await t(guild_id, "pts_ok")).format(sinal=sinal, qtd=quantidade, nome=nome))
        await atualizar_hall_da_fama(bot, ctx.guild)

    @bot.command(name="resetar")
    @commands.has_permissions(administrator=True)
    async def resetar(ctx):
        guild_id = str(ctx.guild.id)
        if not await verificar_premium(guild_id):
            await ctx.send("👑 Este comando é exclusivo do **Rogerinho Pro**!\nVeja os planos em: https://rogerinho-bot.vercel.app/#precos")
            return
        await database.db_delete("ranking", {"id_servidor": guild_id})
        await ctx.send(await t(guild_id, "rank_resetado"))
        await atualizar_hall_da_fama(bot, ctx.guild)