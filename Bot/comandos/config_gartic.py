import discord
from discord import app_commands
import database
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
        tem_pro = await verificar_premium(guild_id)
        ping = round(interaction.client.latency * 1000)
        
        # Formatação
        canal_txt = f"📍 <#{canal_id}>" if canal_id else "🌍 Todos os canais"
        status_emoji = "🟢" if ativo else "🔴"
        status_txt = "Sistema Operacional" if ativo else "Sistema Desativado"
        cor_ping = 0x00FF00 if ping < 150 else (0xFFFF00 if ping < 300 else 0xFF0000)

        embed = discord.Embed(
            title="📊 Status do Sistema | Rogerinho",
            description=f"Diagnóstico para: **{interaction.guild.name}**",
            color=cor_ping
        )

        # O SEGREDO DO ALINHAMENTO: Texto colado na aspa tripla sem espaços
        val_conexao = f"""```yaml
Ping: {ping}ms
Versão: 3.11-Stable```"""
        
        embed.add_field(name="📡 Conexão", value=val_conexao, inline=False)

        detalhes = (
            f"**Status:** {status_emoji} {status_txt}\n"
            f"**Canal:** {canal_txt}\n"
            f"**Plano:** {'`💎 PREMIUM`' if tem_pro else '`🆓 FREE`'}"
        )
        embed.add_field(name="⚙️ Configurações", value=detalhes, inline=True)

        embed.set_footer(text=f"ID: {guild_id}")
        embed.set_thumbnail(url=interaction.client.user.display_avatar.url)

        await interaction.response.send_message(embed=embed, ephemeral=True)