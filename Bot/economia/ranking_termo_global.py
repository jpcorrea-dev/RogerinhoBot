import discord
from discord import app_commands
import database
from economia.ranking_termo_canvas import gerar_ranking_termo_canvas
from utils.visual import cores, MARCA

TABELA = "ranking_termo_global"


async def somar_pontos_termo(user_id: str, nome: str, pontos: int):
    """Soma pontos do Termo na tabela GLOBAL (independe de servidor), igual à carteira_global de coins."""
    rows  = await database.db_select(TABELA, {"user_id": user_id})
    atual = int(rows[0]["pontos"]) if rows else 0
    await database.db_insert(TABELA, {
        "user_id": user_id, "nome": nome, "pontos": atual + pontos
    }, upsert=True)


async def _buscar_ranking(limit: int = 10):
    return await database.db_select(TABELA, order="pontos.desc", limit=limit)


async def _posicao_usuario(user_id: str, top: list) -> tuple:
    for i, row in enumerate(top):
        if row.get("user_id") == user_id:
            return i + 1, int(row.get("pontos", 0))

    todos = await database.db_select(TABELA, order="pontos.desc")
    for i, row in enumerate(todos):
        if row.get("user_id") == user_id:
            return i + 1, int(row.get("pontos", 0))

    return None, 0


def registrar(bot):

    @bot.tree.command(
        name="termo-ranking",
        description="Veja o ranking global do Termo (pontos de todos os servidores somados)"
    )
    async def termo_ranking(interaction: discord.Interaction):
        await interaction.response.defer()

        user_id = str(interaction.user.id)
        top     = await _buscar_ranking(limit=10)

        if not top:
            await interaction.followup.send(
                "❌ Nenhum dado de ranking do Termo ainda. Jogue com `r!termo` e tente novamente!",
                ephemeral=True
            )
            return

        try:
            buf     = await gerar_ranking_termo_canvas(bot, top)
            arquivo = discord.File(fp=buf, filename="ranking_termo.png")
        except Exception as e:
            print(f"[RANKING-TERMO] Erro canvas: {e}")
            arquivo = None

        pos_real, pontos_real = await _posicao_usuario(user_id, top)

        if pos_real and pos_real <= 10:
            pos_txt = f"🟩 Você está no **top 10** — posição **#{pos_real}** com **{pontos_real:,} pts**"
        elif pos_real:
            pos_txt = f"📍 Sua posição: **#{pos_real}** com **{pontos_real:,} pts** — continue jogando!"
        else:
            pos_txt = "📍 Você ainda não tem pontos no Termo. Use `r!termo` para começar!"

        embed_pub = discord.Embed(
            title="🟩  Ranking Global — Termo",
            description="Quem mais acerta a palavra do dia, em todos os servidores.\n\u200b",
            color=cores.SUCESSO,
        )
        if arquivo:
            embed_pub.set_image(url="attachment://ranking_termo.png")
        embed_pub.set_footer(text=f"{MARCA}  •  Pontos ganhos jogando o Termo")

        embed_priv = discord.Embed(
            description=f"{pos_txt}",
            color=cores.SUCESSO,
        )

        if arquivo:
            await interaction.followup.send(embed=embed_pub, file=arquivo)
        else:
            await interaction.followup.send(embed=embed_pub)

        await interaction.followup.send(embed=embed_priv, ephemeral=True)
