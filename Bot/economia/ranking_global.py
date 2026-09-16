import discord
from discord import app_commands
import database
from economia.ranking_global_canvas import gerar_ranking_global_canvas
from utils.visual import cores, MARCA

SITE_RANKING = "https://rogerinho-bot.vercel.app/coins.html"


async def _buscar_ranking(limit: int = 10):
    return await database.db_select(
        "carteira_global",
        order="coins.desc",
        limit=limit
    )


async def _posicao_usuario(user_id: str, top: list) -> tuple:
    """Retorna (posicao, coins) do usuário. Busca completa se não estiver no top."""
    for i, row in enumerate(top):
        if row.get("user_id") == user_id:
            return i + 1, int(row.get("coins", 0))

    todos = await database.db_select("carteira_global", order="coins.desc")
    for i, row in enumerate(todos):
        if row.get("user_id") == user_id:
            return i + 1, int(row.get("coins", 0))

    return None, 0


def registrar(bot):

    @bot.tree.command(
        name="ranking-global",
        description="Veja o ranking global de Roger Coins de todos os servidores"
    )
    async def ranking_global(interaction: discord.Interaction):
        await interaction.response.defer()

        user_id = str(interaction.user.id)
        top     = await _buscar_ranking(limit=10)

        if not top:
            await interaction.followup.send(
                "❌ Nenhum dado de ranking encontrado ainda. Jogue um minigame e tente novamente!",
                ephemeral=True
            )
            return

        # ── Gera o canvas dourado ──────────────────────────────────────────────
        try:
            buf    = await gerar_ranking_global_canvas(bot, top)
            arquivo = discord.File(fp=buf, filename="ranking_global.png")
        except Exception as e:
            print(f"[RANKING-GLOBAL] Erro canvas: {e}")
            arquivo = None

        # ── Posição do usuário ─────────────────────────────────────────────────
        pos_real, coins_real = await _posicao_usuario(user_id, top)

        if pos_real and pos_real <= 10:
            pos_txt = f"🏆 Você está no **top 10** — posição **#{pos_real}** com **{coins_real:,} 🪙**"
        elif pos_real:
            pos_txt = f"📍 Sua posição: **#{pos_real}** com **{coins_real:,} 🪙** — continue jogando!"
        else:
            pos_txt = "📍 Você ainda não tem Roger Coins. Use `r!trabalhar` para começar!"

        # ── Embed público (canvas) ─────────────────────────────────────────────
        embed_pub = discord.Embed(
            title="🌍  Ranking Global — Roger Coins",
            description=(
                "Os maiores acumuladores de Roger Coins em todos os servidores.\n\u200b"
            ),
            color=cores.PREMIUM
        )
        if arquivo:
            embed_pub.set_image(url="attachment://ranking_global.png")
        embed_pub.set_footer(
            text=f"{MARCA}  •  Coins ganhas em minigames, missões e tempo em voz"
        )

        # ── Embed ephemeral (posição + link) — só para quem chamou ────────────
        embed_priv = discord.Embed(
            description=(
                f"{pos_txt}\n\n"
                f"🔗 **[Ver ranking completo no site]({SITE_RANKING})**"
            ),
            color=cores.PRIMARIA
        )

        # Envia o canvas público no canal
        if arquivo:
            await interaction.followup.send(embed=embed_pub, file=arquivo)
        else:
            await interaction.followup.send(embed=embed_pub)

        # Manda a posição + link só para o usuário (ephemeral)
        await interaction.followup.send(embed=embed_priv, ephemeral=True)
