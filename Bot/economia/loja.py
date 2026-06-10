import discord
from discord.ext import commands
from discord import app_commands


# ── LOJA TEMPORARIAMENTE DESATIVADA ─────────────────────────────────────────
# A loja está passando por uma reformulação completa.
# Use LOJA_UPDATE_EMBED para exibir a mensagem padronizada.

# Cole aqui a URL direta do GIF (i.ibb.co/...) após fazer upload no ImgBB
LOJA_GIF = "https://tenor.com/pt-BR/view/midoriya-izuku-my-hero-academia-boku-no-hero-僕のヒーローアカデミア-anime-gif-17770607"

async def _loja_update_embed(interaction_or_ctx):
    """Retorna embed padronizado de loja em update."""
    embed = discord.Embed(
        title="🔨  Loja em reformulação",
        description=(
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "A loja tá passando por um **update completo** e volta muito melhor!\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "**✨  O que vem por aí:**\n\n"
            "🏪  **Loja do Servidor**\n"
            "┗  Cadastre qualquer item e negocie direto com o admin via DM\n\n"
            "🪙  **Loja Rogerinho**\n"
            "┗  Gaste Roger Coins em boosts, títulos e itens de perfil\n\n"
            "🌍  **Ranking Global de Coins**\n"
            "┗  Veja quem manda mais em todos os servidores\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "*Segura a emoção — em breve de volta* 🚧"
        ),
        color=0xF5E642
    )
    embed.set_image(url=LOJA_GIF)
    embed.set_footer(text="Rogerinho  •  Em desenvolvimento 🔧")
    return embed

def registrar(bot):
    loja_group = app_commands.Group(name="loja", description="Gerencia a loja do servidor")

    @loja_group.command(name="adicionar", description="Adiciona um item à loja")
    async def loja_adicionar(interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=await _loja_update_embed(interaction), ephemeral=True
        )

    @loja_group.command(name="remover", description="Remove um item da loja")
    async def loja_remover(interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=await _loja_update_embed(interaction), ephemeral=True
        )

    @loja_group.command(name="listar", description="Lista os itens da loja")
    async def loja_listar(interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=await _loja_update_embed(interaction), ephemeral=True
        )

    bot.tree.add_command(loja_group)

    @bot.command(name="loja")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def loja(ctx):
        await ctx.send(embed=await _loja_update_embed(ctx))

    @loja.error
    async def loja_error(ctx, error):
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(
                f"⚠️ **Calma lá!** Tente novamente em {error.retry_after:.1f}s.",
                delete_after=5
            )