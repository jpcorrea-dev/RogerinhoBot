import discord
from i18n import t

def registrar(bot):

    @bot.command(name="ajuda")
    async def ajuda(ctx):
        guild_id = str(ctx.guild.id)
        
        # Cor alterada para um dourado/laranja (Premium Feel)
        embed = discord.Embed(
            title=await t(guild_id, "ajuda_titulo"),
            description=await t(guild_id, "ajuda_desc"),
            color=0xF59E0B 
        )

        # Seções Gratuitas (Caixinhas Azuis/Padrão do Discord)[cite: 4, 5]
        embed.add_field(
            name=await t(guild_id, "ajuda_rank_nome"),     
            value=await t(guild_id, "ajuda_rank_valor"),     
            inline=False
        )
        embed.add_field(
            name=await t(guild_id, "ajuda_promo_nome"),    
            value=await t(guild_id, "ajuda_promo_valor"),    
            inline=False
        )
        embed.add_field(
            name=await t(guild_id, "ajuda_economia_nome"), 
            value=await t(guild_id, "ajuda_economia_valor"), 
            inline=False
        )

        # Seção PRO (Destaque Amarelo via Bloco FIX)
        embed.add_field(
            name=await t(guild_id, "ajuda_premium_nome"),  
            value=await t(guild_id, "ajuda_premium_valor"),  
            inline=False
        )

        embed.set_footer(
            text=(await t(guild_id, "ajuda_rodape")).format(nome=ctx.author.name),
            icon_url=ctx.author.display_avatar.url
        )

        await ctx.send(embed=embed)