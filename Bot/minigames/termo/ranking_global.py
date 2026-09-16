import discord
from discord import app_commands
import database
from minigames.termo.termo_ranking_canvas import gerar_termo_ranking_canvas
from utils.visual import cores


async def _buscar_ranking(limit: int = 10):
    return await database.db_select(
        "termo_global",
        order="vitorias.desc,pontos_termo.desc",
        limit=limit
    )


async def _posicao_usuario(user_id: str, top: list) -> tuple:
    """Retorna (posicao, vitorias, pontos) do usuário. Busca completa se não estiver no top."""
    for i, row in enumerate(top):
        if row.get("user_id") == user_id:
            return i + 1, int(row.get("vitorias", 0)), int(row.get("pontos_termo", 0))

    todos = await database.db_select("termo_global", order="vitorias.desc,pontos_termo.desc")
    for i, row in enumerate(todos):
        if row.get("user_id") == user_id:
            return i + 1, int(row.get("vitorias", 0)), int(row.get("pontos_termo", 0))

    return None, 0, 0


def registrar(bot):

    @bot.tree.command(
        name="termo-ranking",
        description="Veja o ranking global do Termo (todos os servidores)"
    )
    async def termo_ranking(interaction: discord.Interaction):
        await interaction.response.defer()

        user_id = str(interaction.user.id)
        top     = await _buscar_ranking(limit=10)

        if not top:
            await interaction.followup.send(
                "❌ Ninguém venceu uma partida de Termo ainda. Jogue com `r!termo` e seja o primeiro do ranking!",
                ephemeral=True
            )
            return

        # ── Gera o canvas do Termo ────────────────────────────────────────────
        try:
            buf     = await gerar_termo_ranking_canvas(bot, top)
            arquivo = discord.File(fp=buf, filename="termo_ranking.png")
        except Exception as e:
            print(f"[TERMO-RANKING] Erro canvas: {e}")
            arquivo = None

        # ── Posição do usuário ─────────────────────────────────────────────────
        pos_real, vitorias_real, pontos_real = await _posicao_usuario(user_id, top)

        if pos_real and pos_real <= 10:
            pos_txt = (f"🏆 Você está no **top 10** — posição **#{pos_real}** "
                       f"com **{vitorias_real} vitória{'s' if vitorias_real != 1 else ''}**")
        elif pos_real:
            pos_txt = (f"📍 Sua posição: **#{pos_real}** "
                       f"com **{vitorias_real} vitória{'s' if vitorias_real != 1 else ''}** — continue jogando!")
        else:
            pos_txt = "📍 Você ainda não venceu nenhuma partida de Termo. Use `r!termo` para começar!"

        # ── Embed público (canvas) ─────────────────────────────────────────────
        embed_pub = discord.Embed(
            title="🟩  Ranking Global — Termo",
            description="Os maiores campeões do Termo em todos os servidores.\n\u200b",
            color=cores.SUCESSO
        )
        if arquivo:
            embed_pub.set_image(url="attachment://termo_ranking.png")
        embed_pub.set_footer(text="Rogerinho  •  Vitórias no minigame Termo")

        # ── Embed ephemeral (posição) — só para quem chamou ─────────────────────
        embed_priv = discord.Embed(description=pos_txt, color=cores.SUCESSO)

        if arquivo:
            await interaction.followup.send(embed=embed_pub, file=arquivo)
        else:
            await interaction.followup.send(embed=embed_pub)

        await interaction.followup.send(embed=embed_priv, ephemeral=True)
