import discord
from discord import app_commands
import database
from economia.premium import verificar_premium

SKINS_CHOICES = [
    app_commands.Choice(name="🏪 Padrão", value="loja-pt.png"),
    app_commands.Choice(name="😺 Cat Kawaii", value="loja-pt-CatKawaii.png"),
    app_commands.Choice(name="🤖 Cyberpunk", value="loja-pt-Cyberpunk.png"),
    app_commands.Choice(name="🏖️ Praia", value="loja-pt-Praia.png"),
    app_commands.Choice(name="👻 Gótico", value="loja-pt-Gotico.png"),
    app_commands.Choice(name="👾 Arcade", value="loja-pt-Arcade.png"),
]

def registrar(bot):

    @bot.tree.command(name="skin-loja", description="Escolha o tema visual da loja (Pro)")
    @app_commands.describe(tema="O tema visual que será aplicado na loja do servidor")
    @app_commands.choices(tema=SKINS_CHOICES)
    @app_commands.checks.has_permissions(administrator=True)
    async def skin_loja(interaction: discord.Interaction, tema: app_commands.Choice[str]):
        guild_id = str(interaction.guild_id)

        # 1. Verifica se é Pro (Mantivemos sua lógica original)
        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/skin-loja` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        arquivo_skin = tema.value 
        nome_skin = tema.name    

        await database.db_insert(
            "config_canais", 
            {"guild_id": guild_id, "skin": arquivo_skin}, 
            upsert=True
        )

        # 5. Responde confirmando
        await interaction.followup.send(
            f"✅ Sucesso! O tema da loja foi alterado para **{nome_skin}**."
        )