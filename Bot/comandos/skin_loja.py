import discord
from discord import app_commands
import database
from economia.premium import verificar_premium


# Skins disponíveis — (nome_display, arquivo_pt, arquivo_en)
SKINS = [
    ("🏪 Padrão",     "loja-pt.png",          "loja-en.png"),
    ("😺 Cat Kawaii", "loja-pt-CatKawaii.png", "loja-en-CatKawaii.png"),
    ("🤖 Cyberpunk",  "loja-pt-Cyberpunk.png", "loja-en-Cyberpunk.png"),
    ("🏖️ Praia",      "loja-pt-Praia.png",     "loja-en-Praia.png"),
    ("👻 Gotico",     "loja-pt-Gotico.png",    "loja-en-Gotico.png"),
    ("👾 Arcade",     "loja-pt-Arcade.png",    "loja-en-Arcade.png"),   
]

async def get_skin_ativa(guild_id: str) -> tuple:
    """Retorna (arquivo_pt, arquivo_en) da skin ativa."""
    # Busca os dados na tabela correta do seu print
    rows = await database.db_select("config_canais", {"guild_id": str(guild_id)})
    skin = rows[0].get("skin") if rows else None
    
    if not skin:
        return "loja-pt.png", "loja-en.png"
    
    # Compara o valor do banco com a lista de SKINS
    for _, pt, en in SKINS:
        if pt == skin:
            return pt, en
            
    return "loja-pt.png", "loja-en.png"

def registrar(bot):

    @bot.tree.command(name="skin-loja", description="Escolha o tema visual da loja (Pro)")
    @app_commands.checks.has_permissions(administrator=True)
    async def skin_loja(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)

        if not await verificar_premium(guild_id):
            await interaction.response.send_message(
                "👑 `/skin-loja` é exclusivo do **Rogerinho Pro**!\n"
                "Veja os planos em: https://rogerinho-bot.vercel.app/#precos",
                ephemeral=True
            )
            return

        config = await database.get_config(guild_id)
        atual  = config.get("skin_loja", "loja-pt.png") if config else "loja-pt.png"

        view = SkinView(guild_id, atual)
        embed = discord.Embed(
            title="🎨 Skin da Loja",
            description="Escolha o tema visual da loja do servidor:",
            color=0xF59E0B
        )
        for nome, pt, _ in SKINS:
            marcado = " ✅" if pt == atual else ""
            embed.add_field(name=f"{nome}{marcado}", value=f"`{pt}`", inline=True)

        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class SkinButton(discord.ui.Button):
    def __init__(self, nome: str, arquivo_pt: str, guild_id: str):
        super().__init__(label=nome, style=discord.ButtonStyle.secondary)
        self.arquivo_pt = arquivo_pt
        self.guild_id   = guild_id

    async def callback(self, interaction: discord.Interaction):
        # Atualiza a coluna 'skin' na tabela 'config_canais'
        await database.db_insert("config_canais",
            {"guild_id": self.guild_id, "skin": self.arquivo_pt}, upsert=True)
        await interaction.response.send_message(
            f"✅ Skin alterada para **{self.label}**!", ephemeral=True
        )

class SkinView(discord.ui.View):
    def __init__(self, guild_id: str, atual: str):
        super().__init__(timeout=60)
        for nome, pt, _ in SKINS:
            btn = SkinButton(nome, pt, guild_id)
            if pt == atual:
                btn.style = discord.ButtonStyle.success
            self.add_item(btn)