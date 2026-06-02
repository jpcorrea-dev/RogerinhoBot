from discord.ext import commands
import database
from i18n import t

def registrar(bot):

    @bot.command(name="set-steam")
    @commands.has_permissions(administrator=True)
    async def set_steam(ctx):
        guild_id = str(ctx.guild.id)
        config   = await database.get_config(guild_id)
        if config and config.get("canal_steam") == ctx.channel.id:
            await ctx.send(await t(guild_id,"steam_ja_config"))
        else:
            await database.db_insert("config_canais",
                {"guild_id": guild_id, "canal_steam": ctx.channel.id}, upsert=True)
            await ctx.send((await t(guild_id,"steam_config_ok")).format(mencao=ctx.channel.mention))
            await ctx.send(await t(guild_id,"steam_buscando"))
            await bot.verificar_promos_pagas(especifico_canal=ctx.channel)

    @set_steam.error
    async def set_steam_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("🔒 Você precisa ser **Administrador** do servidor para usar este comando.", delete_after=10)

    @bot.command(name="set-epic")
    @commands.has_permissions(administrator=True)
    async def set_epic(ctx):
        guild_id = str(ctx.guild.id)
        config   = await database.get_config(guild_id)
        if config and config.get("canal_epic") == ctx.channel.id:
            await ctx.send(await t(guild_id,"epic_ja_config"))
        else:
            await database.db_insert("config_canais",
                {"guild_id": guild_id, "canal_epic": ctx.channel.id}, upsert=True)
            await ctx.send((await t(guild_id,"epic_config_ok")).format(mencao=ctx.channel.mention))
            await ctx.send(await t(guild_id,"epic_buscando"))
            await bot.verificar_epic_gratis(especifico_canal=ctx.channel)

    @set_epic.error
    async def set_epic_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("🔒 Você precisa ser **Administrador** do servidor para usar este comando.", delete_after=10)

    @bot.command(name="set-all")
    @commands.has_permissions(administrator=True)
    async def set_all(ctx):
        await ctx.invoke(bot.get_command("set-steam"))
        await ctx.invoke(bot.get_command("set-epic"))

    @set_all.error
    async def set_all_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("🔒 Você precisa ser **Administrador** do servidor para usar este comando.", delete_after=10)
