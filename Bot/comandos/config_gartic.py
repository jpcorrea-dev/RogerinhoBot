import discord
from discord import app_commands
import database
import time
from economia.premium import verificar_premium

def registrar(bot):

    gartic_group = app_commands.Group(name="config-gartic", description="Configurações do Gartic (Pro)")

    @gartic_group.command(name="ativar", description="Ativa a contagem de pontos do Gartic (Pro)")
    @app_commands.checks.has_permissions(administrator=True)
    async def gartic_ativar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/config-gartic` é exclusivo do **Rogerinho Pro**!\nVeja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True
            )
            return
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "gartic_ativo": True}, upsert=True)
        await interaction.response.send_message("✅ Contagem do Gartic **ativada**!", ephemeral=True)

    @gartic_ativar.error
    async def gartic_ativar_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** do servidor para usar este comando.", ephemeral=True)

    @gartic_group.command(name="desativar", description="Desativa a contagem de pontos do Gartic (Pro)")
    @app_commands.checks.has_permissions(administrator=True)
    async def gartic_desativar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/config-gartic` é exclusivo do **Rogerinho Pro**!\nVeja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True
            )
            return
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "gartic_ativo": False}, upsert=True)
        await interaction.response.send_message("✅ Contagem do Gartic **desativada**!", ephemeral=True)

    @gartic_desativar.error
    async def gartic_desativar_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** do servidor para usar este comando.", ephemeral=True)

    @gartic_group.command(name="canal", description="Define em qual canal o Gartic será monitorado (deixe vazio para todos) (Pro)")
    @app_commands.describe(canal="Canal a monitorar (deixe vazio para monitorar todos)")
    @app_commands.checks.has_permissions(administrator=True)
    async def gartic_canal(interaction: discord.Interaction, canal: discord.TextChannel = None):
        guild_id = str(interaction.guild_id)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/config-gartic` é exclusivo do **Rogerinho Pro**!\nVeja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True
            )
            return
        canal_id = canal.id if canal else None
        await database.db_insert("config_canais",
            {"guild_id": guild_id, "gartic_canal_id": canal_id}, upsert=True)
        if canal:
            await interaction.response.send_message(
                f"✅ Gartic monitorado apenas em {canal.mention}!", ephemeral=True)
        else:
            await interaction.response.send_message(
                "✅ Gartic monitorado em **todos os canais**!", ephemeral=True)

    @gartic_canal.error
    async def gartic_canal_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** do servidor para usar este comando.", ephemeral=True)

    bot.tree.add_command(gartic_group)

    # COMANDO STATUS (Agora é um comando independente: /status)
    @bot.tree.command(name="status", description="Central de status e latência do Rogerinho")
    @app_commands.checks.has_permissions(administrator=True)
    async def status_global(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        config = await database.get_config(guild_id)

        # Coleta de dados
        ativo = config.get("gartic_ativo", True) if config else True
        canal_id = config.get("gartic_canal_id") if config else None
        ping = round(interaction.client.latency * 1000)

        # Busca dados reais do premium no banco
        rows = await database.db_select("premium", {"guild_id": guild_id})
        agora = int(time.time())
        tem_pro = False
        expira_em = 0
        if rows:
            row = rows[0]
            expira_em = int(row.get("expira_em", 0))
            tem_pro = bool(row.get("ativo")) and expira_em > agora
            # Se o registro diz ativo mas já expirou, corrige automaticamente
            if bool(row.get("ativo")) and expira_em <= agora:
                await database.db_update(
                    "premium",
                    {"guild_id": guild_id},
                    {"ativo": False, "expira_em": 0}
                )

        # Formatação
        canal_txt = f"📍 <#{canal_id}>" if canal_id else "🌍 Todos os canais"
        status_emoji = "🟢" if ativo else "🔴"
        status_txt = "Tudo Normal" if ativo else "Sistema Desativado"
        cor_ping = 0x00FF00 if ping < 150 else (0xFFFF00 if ping < 300 else 0xFF0000)

        # Linha do plano com data de expiração
        if tem_pro and expira_em:
            dias_restantes = max(0, (expira_em - agora) // 86400)
            horas_restantes = max(0, ((expira_em - agora) % 86400) // 3600)
            plano_txt = f"`💎 PREMIUM` — expira <t:{expira_em}:D> ({dias_restantes}d {horas_restantes}h restantes)"
        else:
            plano_txt = "`🆓 FREE`"

        embed = discord.Embed(
            title="📊 Status do Sistema | Rogerinho",
            description=f"Diagnóstico para: **{interaction.guild.name}**",
            color=cor_ping
        )

        val_conexao = f"""```yaml\nPing: {ping}ms\nVersão: 3.11-Stable```"""
        embed.add_field(name="📡 Conexão", value=val_conexao, inline=False)

        detalhes = (
            f"**Status:** {status_emoji} {status_txt}\n"
            f"**Canal:** {canal_txt}\n"
            f"**Plano:** {plano_txt}"
        )
        embed.add_field(name="⚙️ Configurações", value=detalhes, inline=False)

        embed.set_footer(text=f"ID: {guild_id}")
        embed.set_thumbnail(url=interaction.client.user.display_avatar.url)

        await interaction.response.send_message(embed=embed, ephemeral=True)
    @status_global.error
    async def status_global_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** do servidor para usar este comando.", ephemeral=True)
