import discord
from discord import app_commands
import database


MEDALHAS = ["🥇", "🥈", "🥉"]
COINS_EMOJI = "💰"


async def _buscar_ranking(limit: int = 10):
    """Retorna os top N usuários ordenados por coins DESC."""
    rows = await database.db_select(
        "carteira_global",
        order="coins.desc",
        limit=limit
    )
    return rows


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
                "❌ Nenhum dado de ranking encontrado ainda.", ephemeral=True
            )
            return

        # ── Monta o embed ──────────────────────────────────────────────────────
        embed = discord.Embed(
            title="🌍  Ranking Global — Roger Coins",
            description="Os maiores acumuladores de Roger Coins em todos os servidores.\n\u200b",
            color=0xF5C518
        )

        linhas = []
        posicao_usuario = None

        for i, row in enumerate(top):
            uid    = row.get("user_id", "")
            coins  = int(row.get("coins", 0))
            nome   = row.get("nome") or f"Usuário #{uid[:6]}"
            pos    = i + 1

            if uid == user_id:
                posicao_usuario = (pos, coins)

            medalha = MEDALHAS[i] if i < 3 else f"`#{pos}`"
            destaque = "**" if uid == user_id else ""
            linhas.append(
                f"{medalha}  {destaque}{discord.utils.escape_markdown(nome)}{destaque}"
                f"  —  {coins:,} {COINS_EMOJI}"
            )

        embed.add_field(
            name="🏆  Top 10",
            value="\n".join(linhas),
            inline=False
        )

        # ── Posição do usuário (fora do top 10) ───────────────────────────────
        if posicao_usuario:
            pos, coins = posicao_usuario
            if pos <= 10:
                embed.add_field(
                    name="\u200b",
                    value=f"📍 Você está em **#{pos}** com **{coins:,} {COINS_EMOJI}** — você está no top 10!",
                    inline=False
                )
        else:
            # Precisa buscar posição real do usuário
            todos = await database.db_select("carteira_global", order="coins.desc")
            pos_real  = None
            coins_real = 0
            for i, row in enumerate(todos):
                if row.get("user_id") == user_id:
                    pos_real  = i + 1
                    coins_real = int(row.get("coins", 0))
                    break

            if pos_real:
                embed.add_field(
                    name="\u200b",
                    value=(
                        f"📍 Sua posição: **#{pos_real}** com **{coins_real:,} {COINS_EMOJI}**\n"
                        f"Continue jogando para subir no ranking!"
                    ),
                    inline=False
                )
            else:
                embed.add_field(
                    name="\u200b",
                    value=f"📍 Você ainda não tem Roger Coins. Use `r!trabalhar` para começar!",
                    inline=False
                )

        embed.set_footer(
            text="Rogerinho  •  Roger Coins são ganhos em minigames, missões e tempo em voz"
        )
        embed.set_thumbnail(url="https://cdn.discordapp.com/emojis/1489619045115494461.png")

        await interaction.followup.send(embed=embed)
