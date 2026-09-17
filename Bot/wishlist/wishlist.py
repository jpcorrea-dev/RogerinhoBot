import discord
from discord import app_commands
from discord.ui import View, Button, Modal, TextInput
import database
from utils.visual import cores
from utils.emojis import emoji

MAX_WISHLIST = 20   # itens por usuário por servidor


# ── Views ─────────────────────────────────────────────────────────────────────

class WishlistView(View):
    """Menu principal da wishlist com 3 botões."""

    def __init__(self, user_id: str, guild_id: str):
        super().__init__(timeout=120)
        self.user_id  = user_id
        self.guild_id = guild_id

    @discord.ui.button(label="Adicionar", emoji=emoji("joinha", "➕"), style=discord.ButtonStyle.success)
    async def adicionar(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(AdicionarModal(self.user_id, self.guild_id))

    @discord.ui.button(label="Ver lista", emoji="📋", style=discord.ButtonStyle.primary)
    async def ver(self, interaction: discord.Interaction, button: Button):
        await interaction.response.defer(ephemeral=True)
        embed = await _embed_lista(self.user_id, self.guild_id)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Remover", emoji=emoji("triste", "🗑"), style=discord.ButtonStyle.danger)
    async def remover(self, interaction: discord.Interaction, button: Button):
        await interaction.response.defer(ephemeral=True)
        itens = await _buscar_itens(self.user_id, self.guild_id)
        if not itens:
            await interaction.followup.send(
                "❌ Sua wishlist está vazia.", ephemeral=True)
            return
        view = RemoverView(self.user_id, self.guild_id, itens)
        await interaction.followup.send(
            "Selecione o jogo para remover:", view=view, ephemeral=True)


class RemoverView(View):
    """Select menu dinâmico para remover um item da wishlist."""

    def __init__(self, user_id: str, guild_id: str, itens: list):
        super().__init__(timeout=60)
        self.user_id  = user_id
        self.guild_id = guild_id

        opcoes = [
            discord.SelectOption(
                label=item["nome_jogo"][:100],
                value=str(item["id"]),
                emoji="🎮" if item["plataforma"] == "steam" else "🎁",
                description=item["plataforma"].capitalize()
            )
            for item in itens[:25]
        ]

        select = discord.ui.Select(
            placeholder="Escolha o jogo para remover...",
            options=opcoes
        )
        select.callback = self._callback
        self.add_item(select)

    async def _callback(self, interaction: discord.Interaction):
        item_id = int(interaction.data["values"][0])
        await database.db_delete("wishlist", {"id": item_id, "user_id": self.user_id})
        await interaction.response.send_message(
            "✅ Jogo removido da wishlist!", ephemeral=True)


# ── Modal para adicionar ──────────────────────────────────────────────────────

class AdicionarModal(Modal, title="Adicionar à Wishlist"):

    nome = TextInput(
        label="Nome do jogo",
        placeholder="Ex: Elden Ring, Hades, Cyberpunk 2077...",
        min_length=2,
        max_length=100
    )
    plataforma = TextInput(
        label="Plataforma (steam ou epic)",
        placeholder="steam  ou  epic",
        min_length=4,
        max_length=5,
        default="steam"
    )

    def __init__(self, user_id: str, guild_id: str):
        super().__init__()
        self.user_id  = user_id
        self.guild_id = guild_id

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        plat = self.plataforma.value.strip().lower()
        if plat not in ("steam", "epic"):
            await interaction.followup.send(
                "❌ Plataforma inválida. Use `steam` ou `epic`.", ephemeral=True)
            return

        nome_jogo = self.nome.value.strip()

        # Verifica limite
        itens = await _buscar_itens(self.user_id, self.guild_id)
        if len(itens) >= MAX_WISHLIST:
            await interaction.followup.send(
                f"❌ Limite de {MAX_WISHLIST} jogos na wishlist atingido. Remova algum antes.",
                ephemeral=True)
            return

        # Verifica duplicata
        nomes = [i["nome_jogo"].lower() for i in itens]
        if nome_jogo.lower() in nomes:
            await interaction.followup.send(
                f"⚠️ **{nome_jogo}** já está na sua wishlist.", ephemeral=True)
            return

        # Busca app_id na Steam se for steam
        app_id = None
        if plat == "steam":
            app_id = await _buscar_appid_steam(nome_jogo)

        await database.db_insert("wishlist", {
            "user_id":    self.user_id,
            "guild_id":   self.guild_id,
            "nome_jogo":  nome_jogo,
            "plataforma": plat,
            "app_id":     str(app_id) if app_id else None,
            "notificado": False,
        })

        plat_emoji = "🎮" if plat == "steam" else "🎁"
        aviso_appid = ""
        if plat == "steam" and not app_id:
            aviso_appid = "\n⚠️ Não encontrei esse jogo na Steam — verifique o nome. O alerta pode não funcionar."

        await interaction.followup.send(
            f"✅ **{nome_jogo}** adicionado à wishlist! {plat_emoji}{aviso_appid}\n"
            f"Você será avisado quando entrar em promoção.",
            ephemeral=True)


# ── Helpers de banco ──────────────────────────────────────────────────────────

async def _buscar_itens(user_id: str, guild_id: str) -> list:
    return await database.db_select("wishlist", {
        "user_id":  user_id,
        "guild_id": guild_id,
    }) or []


async def _embed_lista(user_id: str, guild_id: str) -> discord.Embed:
    itens = await _buscar_itens(user_id, guild_id)

    embed = discord.Embed(
        title="🔔  Sua Wishlist",
        color=cores.PREMIUM
    )

    if not itens:
        embed.description = "Sua wishlist está vazia.\nUse **➕ Adicionar** para incluir jogos!"
        return embed

    steam_itens = [i for i in itens if i["plataforma"] == "steam"]
    epic_itens  = [i for i in itens if i["plataforma"] == "epic"]

    if steam_itens:
        linhas = "\n".join(f"🎮 {i['nome_jogo']}" for i in steam_itens)
        embed.add_field(name="Steam", value=linhas, inline=False)

    if epic_itens:
        linhas = "\n".join(f"🎁 {i['nome_jogo']}" for i in epic_itens)
        embed.add_field(name="Epic Games", value=linhas, inline=False)

    embed.set_footer(text=f"{len(itens)}/{MAX_WISHLIST} jogos • Rogerinho Wishlist")
    return embed


# ── Steam: busca AppID por nome ───────────────────────────────────────────────

async def _buscar_appid_steam(nome: str) -> int | None:
    import aiohttp
    try:
        async with aiohttp.ClientSession() as s:
            url = "https://api.steampowered.com/ISteamApps/GetAppList/v2/"
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data  = await r.json()
                apps  = data.get("applist", {}).get("apps", [])
                nome_l = nome.lower()
                # Busca exata primeiro, depois parcial
                for app in apps:
                    if app.get("name", "").lower() == nome_l:
                        return app["appid"]
                for app in apps:
                    if nome_l in app.get("name", "").lower():
                        return app["appid"]
    except Exception:
        pass
    return None


# ── Comando /wishlist ─────────────────────────────────────────────────────────

def registrar(bot):

    @bot.tree.command(
        name="wishlist",
        description="Gerencie sua lista de jogos — avisa quando entrar em promoção"
    )
    @app_commands.guild_only()
    async def wishlist(interaction: discord.Interaction):
        user_id  = str(interaction.user.id)
        guild_id = str(interaction.guild_id)

        itens = await _buscar_itens(user_id, guild_id)

        embed = discord.Embed(
            title="🔔  Wishlist — Roger",
            description=(
                "Adicione jogos e o Rogerinho te avisa quando entrarem em promoção "
                "na **Steam** ou **Epic Games**.\n\u200b"
            ),
            color=cores.PREMIUM
        )
        embed.add_field(
            name="📊 Status",
            value=f"`{len(itens)}/{MAX_WISHLIST}` jogos na sua lista",
            inline=False
        )
        embed.set_footer(text="Rogerinho Wishlist  •  Steam + Epic Games")

        view = WishlistView(user_id, guild_id)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
