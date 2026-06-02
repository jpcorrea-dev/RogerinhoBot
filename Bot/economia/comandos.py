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

    @set_ranking.error
    async def set_ranking_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("🔒 Você precisa ser **Administrador** do servidor para usar este comando.", delete_after=10)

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

    @ajustar_pontos.error
    async def ajustar_pontos_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("🔒 Você precisa ser **Administrador** do servidor para usar este comando.", delete_after=10)
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send("❌ Uso correto: `r!set-pts @usuário <quantidade>`\nEx: `r!set-pts @João +10` ou `r!set-pts @João -5`", delete_after=15)
        elif isinstance(error, commands.BadArgument):
            await ctx.send("❌ Membro não encontrado. Mencione um usuário válido do servidor.", delete_after=10)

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

    @resetar.error
    async def resetar_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("🔒 Você precisa ser **Administrador** do servidor para usar este comando.", delete_after=10)