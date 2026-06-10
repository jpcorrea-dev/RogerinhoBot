import discord
from discord.ext import commands
from discord import app_commands


# ── LOJA TEMPORARIAMENTE DESATIVADA ─────────────────────────────────────────
# A loja está passando por uma reformulação completa.
# Use LOJA_UPDATE_EMBED para exibir a mensagem padronizada.

LOJA_GIF = "https://tenor.com/pt-BR/view/midoriya-izuku-my-hero-academia-boku-no-hero-僕のヒーローアカデミア-anime-gif-17770607"

async def _loja_update_embed(interaction_or_ctx):
    """Retorna embed padronizado de loja em update."""
    embed = discord.Embed(
        title="🛠️ Loja em atualização",
        description=(
            "A loja está passando por uma **reformulação completa**!\n\n"
            "**O que vem por aí:**\n"
            "🏪 **Loja do Servidor** — anuncie qualquer coisa e negocie direto com o admin\n"
            "🪙 **Loja Rogerinho** — gaste Roger Coins em itens de perfil, boosts e muito mais\n"
            "🌍 **Ranking Global** — veja quem tem mais coins em todos os servidores\n\n"
            "*Em breve de volta, mais organizado e muito melhor.*"
        ),
        color=0xF5E642
    )
    embed.set_image(url=LOJA_GIF)
    embed.set_footer(text="Rogerinho • Em desenvolvimento 🔧")
    return embed

def registrar(bot):
    loja_group = app_commands.Group(name="loja", description="Gerencia a loja do servidor")

    @loja_group.command(name="adicionar", description="Adiciona um item à loja")
    async def loja_adicionar(interaction: discord.Interaction, **kwargs):
        await interaction.response.send_message(
            embed=await _loja_update_embed(interaction), ephemeral=True
        )

    @loja_group.command(name="remover", description="Remove um item da loja")
    async def loja_remover(interaction: discord.Interaction, **kwargs):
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