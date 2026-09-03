import discord
from discord import app_commands
import database
import time
from economia.premium import verificar_premium


def registrar(bot):

    # ── /gartic (grupo Pro) ───────────────────────────────────────────────────

    gartic_group = app_commands.Group(
        name="gartic",
        description="Configurações do sistema de pontuação Gartic (Pro)"
    )

    @gartic_group.command(name="ativar", description="Ativa a contagem de pontos do Gartic Phone (Pro)")
    @app_commands.checks.has_permissions(administrator=True)
    async def gartic_ativar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/gartic ativar` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True)
            return
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "gartic_ativo": True}, upsert=True)
        await interaction.response.send_message(
            "✅ Contagem de pontos do **Gartic Phone** ativada!\n"
            "O Rogerinho vai monitorar os resultados e atualizar o Hall da Fama automaticamente.",
            ephemeral=True)

    @gartic_group.command(name="desativar", description="Desativa a contagem de pontos do Gartic Phone (Pro)")
    @app_commands.checks.has_permissions(administrator=True)
    async def gartic_desativar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/gartic desativar` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True)
            return
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "gartic_ativo": False}, upsert=True)
        await interaction.response.send_message(
            "🔴 Contagem de pontos do **Gartic Phone** desativada.",
            ephemeral=True)

    @gartic_group.command(name="canal", description="Define o canal monitorado para pontuação do Gartic (Pro)")
    @app_commands.describe(canal="Canal de texto onde o Gartic Phone é jogado")
    @app_commands.checks.has_permissions(administrator=True)
    async def gartic_canal(interaction: discord.Interaction, canal: discord.TextChannel):
        guild_id = str(interaction.guild_id)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/gartic canal` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True)
            return
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "gartic_canal_id": str(canal.id)}, upsert=True)
        await interaction.response.send_message(
            f"📍 Canal do Gartic Phone definido para {canal.mention}.\n"
            "O bot só vai contabilizar pontos de partidas encerradas nesse canal.",
            ephemeral=True)

    # Erros de permissão para o grupo gartic
    @gartic_ativar.error
    @gartic_desativar.error
    @gartic_canal.error
    async def gartic_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** para usar este comando.", ephemeral=True)

    bot.tree.add_command(gartic_group)

    # ── /status (independente, sem Pro) ──────────────────────────────────────

    @bot.tree.command(name="status", description="Central de status e latência do Rogerinho")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def status_global(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        config   = await database.get_config(guild_id)

        ativo    = config.get("gartic_ativo", True) if config else True
        canal_id = config.get("gartic_canal_id") if config else None
        ping     = round(interaction.client.latency * 1000)

        rows    = await database.db_select("premium", {"guild_id": guild_id})
        agora   = int(time.time())
        tem_pro = False
        expira_em = 0
        if rows:
            row       = rows[0]
            expira_em = int(row.get("expira_em", 0))
            tem_pro   = bool(row.get("ativo")) and expira_em > agora
            if bool(row.get("ativo")) and expira_em <= agora:
                await database.db_update("premium",
                    {"guild_id": guild_id}, {"ativo": False, "expira_em": 0})

        canal_txt    = f"📍 <#{canal_id}>" if canal_id else "🌍 Todos os canais"
        status_emoji = "🟢" if ativo else "🔴"
        status_txt   = "Tudo Normal" if ativo else "Sistema Desativado"
        cor_ping     = 0x00FF00 if ping < 150 else (0xFFFF00 if ping < 300 else 0xFF0000)

        if tem_pro and expira_em:
            dias  = max(0, (expira_em - agora) // 86400)
            horas = max(0, ((expira_em - agora) % 86400) // 3600)
            plano_txt = f"`💎 PREMIUM` — expira <t:{expira_em}:D> ({dias}d {horas}h restantes)"
        else:
            plano_txt = "`🆓 FREE`"

        embed = discord.Embed(
            title="📊 Status do Sistema | Rogerinho",
            description=f"Diagnóstico para: **{interaction.guild.name}**",
            color=cor_ping
        )
        embed.add_field(
            name="📡 Conexão",
            value=f"```yaml\nPing: {ping}ms\nVersão: 3.11-Stable```",
            inline=False
        )
        embed.add_field(
            name="⚙️ Configurações",
            value=(
                f"**Status Gartic:** {status_emoji} {status_txt}\n"
                f"**Canal Gartic:** {canal_txt}\n"
                f"**Plano:** {plano_txt}"
            ),
            inline=False
        )
        embed.set_footer(text=f"ID: {guild_id}")
        embed.set_thumbnail(url=interaction.client.user.display_avatar.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @status_global.error
    async def status_global_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** para usar este comando.", ephemeral=True)
