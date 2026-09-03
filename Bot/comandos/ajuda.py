import discord
from i18n import t
from economia.premium import verificar_premium

class AjudaView(discord.ui.View):
    def __init__(self, guild_id, autor, is_premium=False):
        super().__init__(timeout=60)
        self.guild_id   = guild_id
        self.autor      = autor
        self.is_premium = is_premium
        self.add_item(AjudaSelect(guild_id, is_premium))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.autor:
            await interaction.response.send_message("❌ Só quem usou o comando pode navegar no menu!", ephemeral=True)
            return False
        return True

class AjudaSelect(discord.ui.Select):
    def __init__(self, guild_id, is_premium=False):
        self.guild_id   = guild_id
        self.is_premium = is_premium
        options = [
            discord.SelectOption(label="Início",       emoji="🏠", value="home"),
            discord.SelectOption(label="Configuração", emoji="⚙️", value="config"),
            discord.SelectOption(label="Minigames",    emoji="🎮", value="minigames"),
            discord.SelectOption(label="Truco",        emoji="🃏", value="truco"),
            discord.SelectOption(label="Ranking",      emoji="🏆", value="rank"),
            discord.SelectOption(label="Promoções",    emoji="💰", value="promo"),
            discord.SelectOption(label="Economia",     emoji="🪙", value="economia"),
            discord.SelectOption(label="Loja",         emoji="🏪", value="loja"),
            discord.SelectOption(label="Steam",        emoji="🎯", value="steam"),
            discord.SelectOption(label="Premium",      emoji="👑", value="premium"),
        ]
        if is_premium:
            options.insert(-1, discord.SelectOption(label="Comandos Pro", emoji="✨", value="pro"))
        super().__init__(placeholder="Escolha uma categoria...", options=options)

    async def callback(self, interaction: discord.Interaction):
        COR_PRO = 0xF59E0B
        embed = discord.Embed(color=COR_PRO)

        if self.values[0] == "home":
            embed.title       = await t(self.guild_id, "ajuda_home_titulo")
            embed.description = await t(self.guild_id, "ajuda_home_desc")
            
            # Adiciona o avatar do bot no canto superior direito
            embed.set_thumbnail(url=interaction.client.user.display_avatar.url)
            
            # Colunas de links inspiradas na Loritta (image_b1fdea.png)
            embed.add_field(
                name="📋 Lista de Comandos", 
                value="https://rogerinho-bot.vercel.app/#comandos", 
                inline=True
            )
            embed.add_field(
                name="⚙️ Meu Dashboard", 
                value="O lugar para configurar seu servidor!\nhttps://rogerinho-bot.vercel.app/dashboard.html", 
                inline=True
            )
            embed.add_field(
                name="🌐 Site Oficial", 
                value="Visite a nossa página!\nhttps://rogerinho-bot.vercel.app", 
                inline=True
            )

        elif self.values[0] == "rank":
            embed.title       = await t(self.guild_id, "ajuda_rank_nome")
            embed.description = await t(self.guild_id, "ajuda_rank_valor")

        elif self.values[0] == "promo":
            embed.title       = await t(self.guild_id, "ajuda_promo_nome")
            embed.description = await t(self.guild_id, "ajuda_promo_valor")

        elif self.values[0] == "economia":
            embed.title       = await t(self.guild_id, "ajuda_economia_nome")
            embed.description = await t(self.guild_id, "ajuda_economia_valor")

        elif self.values[0] == "loja":
            embed.title = "🏪 Loja do Servidor"
            embed.color = 0x5865F2
            embed.description = (
                "Loja com produtos de verdade (não é Roger Coins) — pagamento via **Pix**, "
                "com QR Code gerado na hora.\n\n"
                "**🛒 Pra quem compra**\n"
                "`r!loja` — Veja onde os produtos estão publicados e como funciona\n"
                "`r!meuspedidos` — Veja o histórico dos seus pedidos nesse servidor\n\n"
                "**🛠️ Pra administradores**\n"
                "Produtos, chave Pix, cargo de staff e canais são configurados pelo "
                "[Dashboard](https://rogerinho-bot.vercel.app/dashboard.html), na aba **Loja Manual**."
            )

        elif self.values[0] == "config":
            embed.title       = await t(self.guild_id, "ajuda_config_nome")
            desc              = await t(self.guild_id, "ajuda_config_valor")
            nota_pro = "\n\n> 👑 **Comandos marcados com 👑 são exclusivos do Rogerinho Pro.**"
            embed.description = desc + nota_pro

        elif self.values[0] == "minigames":
            embed.title       = await t(self.guild_id, "ajuda_mini_nome")
            embed.description = await t(self.guild_id, "ajuda_mini_valor")

        elif self.values[0] == "truco":
            embed.title       = "🃏 Truco"
            embed.description = await t(self.guild_id, "ajuda_truco_valor")
            embed.add_field(
                name  = await t(self.guild_id, "ajuda_truco_paulista_nome"),
                value = await t(self.guild_id, "ajuda_truco_paulista_valor"),
                inline=False
            )
            embed.add_field(
                name  = await t(self.guild_id, "ajuda_truco_mineiro_nome"),
                value = await t(self.guild_id, "ajuda_truco_mineiro_valor"),
                inline=False
            )

        elif self.values[0] == "steam":
            embed.title = "🎯  Steam"
            embed.color = 0x66C0F4
            embed.description = (
                "Conecte sua conta Steam e mostre sua vida gamer!\n\n"
                "**🔗 Vincular conta**\n"
                "`/steam conectar` — Cola o link do seu perfil Steam\n\n"
                "**🃏 Card de perfil**\n"
                "`/steam perfil` — Veja seu card com jogos recentes e nível\n"
                "`/steam perfil @alguem` — Veja o card de outro usuário\n\n"
                "**🏆 Conquistas**\n"
                "O bot monitora suas conquistas automaticamente e posta no canal configurado.\n\n"
                "**⚙️ Configuração (admin)**\n"
                "`/config steam canal` — Define onde as conquistas serão anunciadas\n\n"
                "> 🔒 Seu perfil Steam precisa ser **público** para funcionar."
            )

        elif self.values[0] == "premium":
            embed.title       = await t(self.guild_id, "ajuda_premium_nome")
            embed.description = await t(self.guild_id, "ajuda_premium_valor")

        elif self.values[0] == "pro":
            embed.title = "✨ Comandos Exclusivos Pro"
            embed.color = 0xA855F7
            embed.description = (
                "Seu servidor tem **Rogerinho Pro** ativo! 🎉\n\n"
                "**🎮 Gartic Phone**\n"
                "`/gartic ativar` — Ativa contagem automática de pontos\n"
                "`/gartic desativar` — Desativa a contagem\n"
                "`/gartic canal` — Define o canal monitorado\n\n"
                "**📊 Hall da Fama**\n"
                "`/set-pts @membro valor` — Dá ou tira pontos manualmente\n"
                "`/resetar` — Apaga a pontuação de todos (com confirmação)\n\n"
                "**📊 Dashboard**\n"
                "Acesse o painel em [rogerinho-bot.vercel.app](https://rogerinho-bot.vercel.app) "
                "para gerenciar tudo visualmente!"
            )

        embed.set_footer(text=f"Solicitado por {self.view.autor.name}", icon_url=self.view.autor.display_avatar.url)
        await interaction.response.edit_message(embed=embed)

def registrar(bot):
    async def _enviar_ajuda(guild_id, autor, send_fn, is_premium=False):
        embed = discord.Embed(
            title       = await t(guild_id, "ajuda_home_titulo"),
            description = await t(guild_id, "ajuda_home_desc"),
            color       = 0xF59E0B
        )
        # Seta o thumbnail inicial com o avatar do bot
        embed.set_thumbnail(url=bot.user.display_avatar.url)
        
        # Grid inicial de links estruturado em colunas
        embed.add_field(
            name="📋 Lista de Comandos", 
            value="https://rogerinho-bot.vercel.app/#comandos", 
            inline=True
        )
        embed.add_field(
            name="⚙️ Meu Dashboard", 
            value="O lugar para configurar seu servidor!\nhttps://rogerinho-bot.vercel.app/dashboard.html", 
            inline=True
        )
        embed.add_field(
            name="🌐 Site Oficial", 
            value="Visite a nossa página!\nhttps://rogerinho-bot.vercel.app", 
            inline=True
        )
        
        embed.set_footer(text=f"Solicitado por {autor.name}", icon_url=autor.display_avatar.url)
        view = AjudaView(guild_id, autor, is_premium=is_premium)
        await send_fn(embed=embed, view=view)

    @bot.command(name="ajuda")
    async def ajuda(ctx):
        guild_id   = str(ctx.guild.id) if ctx.guild else "dm"
        is_premium = await verificar_premium(guild_id)
        await _enviar_ajuda(guild_id, ctx.author, ctx.send, is_premium)

    @bot.tree.command(name="ajuda", description="📖 Veja todos os comandos do Rogerinho")
    async def ajuda_slash(interaction: discord.Interaction):
        guild_id   = str(interaction.guild_id) if interaction.guild_id else "dm"
        is_premium = await verificar_premium(guild_id)
        await interaction.response.defer(ephemeral=False)
        # Agora o comando Slash reutiliza a estrutura centralizada sem duplicar código
        await _enviar_ajuda(guild_id, interaction.user, interaction.followup.send, is_premium)