import discord
from i18n import t

class AjudaView(discord.ui.View):
    def __init__(self, guild_id, autor):
        super().__init__(timeout=60)
        self.guild_id = guild_id
        self.autor = autor
        self.add_item(AjudaSelect(guild_id))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.autor:
            await interaction.response.send_message("❌ Só quem usou o comando pode navegar no menu!", ephemeral=True)
            return False
        return True

class AjudaSelect(discord.ui.Select):
    def __init__(self, guild_id):
        self.guild_id = guild_id
        options = [
            discord.SelectOption(label="Configuração", value="config",emoji="⚙️"),
            discord.SelectOption(label="Minigames",value="minigames",emoji="🎮"),
            discord.SelectOption(label="Início", emoji="🏠", value="home"),
            discord.SelectOption(label="Ranking", emoji="🏆", value="rank"),
            discord.SelectOption(label="Promoções", emoji="💸​", value="promo"),
            discord.SelectOption(label="Economia", emoji="🪙", value="economia"),
            discord.SelectOption(label="Premium", emoji="👑", value="premium"),
        ]
        super().__init__(placeholder="Escolha uma categoria...", options=options)

    async def callback(self, interaction: discord.Interaction):
        # Cor Dourada/Premium para o bot inteiro
        COR_PRO = 0xF59E0B 
        embed = discord.Embed(color=COR_PRO)
        
        if self.values[0] == "home":
            embed.title = await t(self.guild_id, "ajuda_home_titulo")
            embed.description = await t(self.guild_id, "ajuda_home_desc")
        
        elif self.values[0] == "rank":
            embed.title = await t(self.guild_id, "ajuda_rank_nome")
            embed.description = await t(self.guild_id, "ajuda_rank_valor")
            
        elif self.values[0] == "promo":
            embed.title = await t(self.guild_id, "ajuda_promo_nome")
            embed.description = await t(self.guild_id, "ajuda_promo_valor")
            
        elif self.values[0] == "economia":
            embed.title = await t(self.guild_id, "ajuda_economia_nome")
            embed.description = await t(self.guild_id, "ajuda_economia_valor")

        elif self.values[0] == "config":
            embed.title = await t(self.guild_id, "ajuda_config_titulo")
            embed.description = await t(self.guild_id,"ajuda_config_desc")

        elif self.values[0] == "minigames":
            embed.title = await t(self.guild_id, "ajuda_mini_titulo")
            embed.description = await t(self.guild_id, "ajuda_mini_desc")  

        elif self.values[0] == "premium":
            embed.title = await t(self.guild_id, "ajuda_premium_nome")
            embed.description = await t(self.guild_id, "ajuda_premium_valor")

        embed.set_footer(text=f"Solicitado por {self.view.autor.name}", icon_url=self.view.autor.display_avatar.url)
        await interaction.response.edit_message(embed=embed)

def registrar(bot):
    @bot.command(name="ajuda")
    async def ajuda(ctx):
        guild_id = str(ctx.guild.id)
        
        embed = discord.Embed(
            title=await t(guild_id, "ajuda_home_titulo"),
            description=await t(guild_id, "ajuda_home_desc"),
            color=0xF59E0B
        )
        embed.set_footer(text=f"Solicitado por {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
        
        view = AjudaView(guild_id, ctx.author)
        await ctx.send(embed=embed, view=view)