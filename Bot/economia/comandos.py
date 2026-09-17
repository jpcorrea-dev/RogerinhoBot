import discord
from discord import app_commands
from discord.ext import commands
import database
from i18n import t
from economia.hall import atualizar_hall_da_fama
from economia.premium import verificar_premium
from utils.visual import cores, aviso
from utils.emojis import emoji


def registrar(bot):

    # ── r!set-ranking (prefixo — mantém) ─────────────────────────────────────

    @bot.command(name="set-ranking")
    @commands.has_permissions(administrator=True)
    async def set_ranking(ctx):
        guild_id = str(ctx.guild.id)
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "canal_ranking": ctx.channel.id}, upsert=True)
        await ctx.send((await t(guild_id, "rank_config_ok")).format(mencao=ctx.channel.mention))
        await atualizar_hall_da_fama(bot, ctx.guild)

    @set_ranking.error
    async def set_ranking_error(ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(
                "🔒 Você precisa ser **Administrador** para usar este comando.", delete_after=10)

    # ── /set-pts (slash Pro) ──────────────────────────────────────────────────

    @bot.tree.command(
        name="set-pts",
        description="Dá ou retira pontos de um membro no Hall da Fama (Pro)"
    )
    @app_commands.guild_only()
    @app_commands.describe(
        membro="Membro que terá os pontos ajustados",
        quantidade="Quantidade de pontos (use negativo para remover, ex: -10)"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def set_pts(interaction: discord.Interaction,
                      membro: discord.Member, quantidade: int):
        guild_id = str(interaction.guild_id)

        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/set-pts` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True)
            return

        user_id = str(membro.id)
        nome    = membro.display_name
        rows    = await database.db_select("ranking",
                    {"user_id": user_id, "id_servidor": guild_id})
        atual   = rows[0]["pontos"] if rows else 0
        novo    = atual + quantidade

        await database.db_insert("ranking",
            {"user_id": user_id, "id_servidor": guild_id, "nome": nome, "pontos": novo},
            upsert=True)

        sinal = "+" if quantidade > 0 else ""
        await interaction.response.send_message(
            (await t(guild_id, "pts_ok")).format(sinal=sinal, qtd=quantidade, nome=nome),
            ephemeral=True)
        await atualizar_hall_da_fama(bot, interaction.guild)

    @set_pts.error
    async def set_pts_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** para usar este comando.", ephemeral=True)

    # ── /resetar (slash Pro) ──────────────────────────────────────────────────

    @bot.tree.command(
        name="resetar",
        description="Apaga a pontuação de todos no Hall da Fama do servidor (Pro)"
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def resetar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)

        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/resetar` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True)
            return

        # Confirmação com botão antes de resetar
        embed = aviso(
            "Confirmar reset",
            "Isso vai **apagar a pontuação de todos** no Hall da Fama.\n"
            "Essa ação **não pode ser desfeita**.\n\nTem certeza?",
        )
        embed.color = cores.ERRO

        class ConfirmarView(discord.ui.View):
            def __init__(self):
                super().__init__(timeout=30)
                self.confirmado = False

            @discord.ui.button(label="Sim, resetar", emoji=emoji("apreensivo", "⚠️"), style=discord.ButtonStyle.danger)
            async def confirmar(self, inter: discord.Interaction, button: discord.ui.Button):
                self.confirmado = True
                await database.db_delete("ranking", {"id_servidor": guild_id})
                await atualizar_hall_da_fama(bot, inter.guild)
                await inter.response.edit_message(
                    content=f"{emoji('confirmado', '✅')} Pontuação resetada com sucesso!",
                    embed=None, view=None)
                self.stop()

            @discord.ui.button(label="Cancelar", emoji=emoji("joinha", "👍"), style=discord.ButtonStyle.secondary)
            async def cancelar(self, inter: discord.Interaction, button: discord.ui.Button):
                await inter.response.edit_message(
                    content=f"{emoji('triste', '❌')} Reset cancelado.", embed=None, view=None)
                self.stop()

        view = ConfirmarView()
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @resetar.error
    async def resetar_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** para usar este comando.", ephemeral=True)
