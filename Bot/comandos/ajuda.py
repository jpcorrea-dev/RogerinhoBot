import discord
from i18n import t

def registrar(bot):

    @bot.command(name="ajuda")
    async def ajuda(ctx):
        guild_id = str(ctx.guild.id)
        embed = discord.Embed(
            title=await t(guild_id,"ajuda_titulo"),
            description=await t(guild_id,"ajuda_desc"),
            color=0x3498db
        )
        embed.add_field(name=await t(guild_id,"ajuda_rank_nome"),     value=await t(guild_id,"ajuda_rank_valor"),     inline=False)
        embed.add_field(name=await t(guild_id,"ajuda_promo_nome"),    value=await t(guild_id,"ajuda_promo_valor"),    inline=False)
        embed.add_field(name=await t(guild_id,"ajuda_economia_nome"), value=await t(guild_id,"ajuda_economia_valor"), inline=False)
        embed.set_footer(
            text=(await t(guild_id,"ajuda_rodape")).format(nome=ctx.author.name),
            icon_url=ctx.author.display_avatar.url
        )
        await ctx.send(embed=embed)
