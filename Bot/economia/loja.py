import discord
from discord.ext import commands

import database
from utils.visual import cores, MARCA

DASHBOARD_URL = "https://rogerinho-bot.vercel.app/dashboard.html"
COR_LOJA = cores.INFO


async def _montar_embed_loja(guild: discord.Guild) -> discord.Embed:
    config = await database.get_config(str(guild.id)) or {}
    produtos = await database.db_select("loja_produtos", {"guild_id": str(guild.id), "publicado": True})
    qtd_produtos = len(produtos) if produtos else 0

    embed = discord.Embed(
        title="🏪 Loja do Servidor",
        description=(
            "Aqui o **admin cadastra produtos de verdade** (não é Roger Coins) — boost, "
            "cargo, serviço, o que for — e a galera compra direto pelo Discord, pagando "
            "por **Pix**.\n\n"
            "**Como funciona pra quem compra:**\n"
            "🛒 Clica em **Comprar** no anúncio do produto\n"
            "🧾 Abre um canal privado só seu, com o QR Code do Pix\n"
            "✅ Depois de pagar, clica em **Já paguei** — a staff confirma e o produto "
            "é entregue (cargo automático, DM ou manual, dependendo do produto)"
        ),
        color=COR_LOJA,
    )

    canais_ids = list(config.get("loja_canais_anuncio") or [])
    if not canais_ids and config.get("loja_canal_anuncio"):
        canais_ids = [config["loja_canal_anuncio"]]
    canais_validos = [c for c in canais_ids if guild.get_channel(int(c))]

    if canais_validos and qtd_produtos:
        mencoes = " ".join(f"<#{c}>" for c in canais_validos)
        plural = "s" if qtd_produtos != 1 else ""
        embed.add_field(
            name="📢 Produtos à venda",
            value=f"{qtd_produtos} produto{plural} publicado{plural} em {mencoes}",
            inline=False,
        )
    else:
        embed.add_field(
            name="📢 Produtos à venda",
            value="Nenhum produto publicado ainda por aqui.",
            inline=False,
        )

    embed.add_field(
        name="🛠️ Pra administradores",
        value=f"Cadastre produtos, defina a chave Pix e configure os canais no painel:\n{DASHBOARD_URL}",
        inline=False,
    )
    embed.set_footer(text=f"{MARCA} • Loja Manual")
    return embed


def _view_dashboard() -> discord.ui.View:
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="Abrir Dashboard", emoji="🌐", url=DASHBOARD_URL, style=discord.ButtonStyle.link))
    return view


def registrar(bot):
    @bot.command(name="loja")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def loja(ctx):
        if not ctx.guild:
            await ctx.send("⚠️ Esse comando só funciona dentro de um servidor.")
            return
        embed = await _montar_embed_loja(ctx.guild)
        await ctx.send(embed=embed, view=_view_dashboard())

    @loja.error
    async def loja_error(ctx, error):
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(
                f"⚠️ **Calma lá!** Tente novamente em {error.retry_after:.1f}s.",
                delete_after=5
            )
