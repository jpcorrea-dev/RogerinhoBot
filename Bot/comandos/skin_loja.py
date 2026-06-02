import discord
from discord import app_commands
import database
from economia.premium import verificar_premium

SKINS = [
    ("🏪 Padrão",     "loja-pt.png",          "loja-en.png"),
    ("😺 Cat Kawaii", "loja-pt-CatKawaii.png", "loja-en-CatKawaii.png"),
    ("🤖 Cyberpunk",  "loja-pt-Cyberpunk.png", "loja-en-Cyberpunk.png"),
    ("🏖️ Praia",      "loja-pt-Praia.png",     "loja-en-Praia.png"),
    ("👻 Gotico",     "loja-pt-Gotico.png",    "loja-en-Gotico.png"),
    ("👾 Arcade",     "loja-pt-Arcade.png",    "loja-en-Arcade.png"),   
]

async def get_skin_ativa(guild_id: str) -> tuple:
    """Retorna (arquivo_pt, arquivo_en) da skin ativa para ser usado no comando da loja."""
    rows = await database.db_select("config_canais", {"guild_id": str(guild_id)})
    skin = rows[0].get("skin") if rows else None
    
    if not skin:
        return "loja-pt.png", "loja-en.png"
    
    for _, pt, en in SKINS:
        if pt == skin:
            return pt, en
            
    return "loja-pt.png", "loja-en.png"

def registrar(bot):
    opcoes_tema = [app_commands.Choice(name=nome, value=pt) for nome, pt, _ in SKINS]

    @bot.tree.command(name="skin-loja", description="Escolha o tema visual da loja (Pro)")
    @app_commands.describe(tema="O tema visual que será aplicado na loja do servidor")
    @app_commands.choices(tema=opcoes_tema)
    @app_commands.checks.has_permissions(administrator=True)
    async def skin_loja(interaction: discord.Interaction, tema: app_commands.Choice[str]):
        guild_id = str(interaction.guild_id)

        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/skin-loja` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        # Salva a escolha do usuário (tema.value é o nome do arquivo .png)
        await database.db_insert(
            "config_canais", 
            {"guild_id": guild_id, "skin": tema.value}, 
            upsert=True
        )

        await interaction.followup.send(
            f"✅ Sucesso! O tema da loja foi alterado para **{tema.name}**."
        )

    @skin_loja.error
    async def skin_loja_error(interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await interaction.response.send_message(
                "🔒 Você precisa ser **Administrador** do servidor para usar este comando.", ephemeral=True)