import sys
import asyncio
import stripe
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from config import VERSAO

import discord
from discord.ext import commands, tasks
from discord import app_commands

from minigames.blackjack import registrar as reg_blackjack

import database
from i18n import t, TEXTOS
from config import BASE_DIR

import steam.perfil      as steam_perfil
import steam.conquistas  as steam_conquistas

import wishlist.wishlist as wl_cmd
import wishlist.monitor  as wl_monitor

import economia.comandos  as eco_cmds
import economia.perfil    as eco_perfil
import economia.moedas    as eco_moedas
import economia.loja      as eco_loja
import economia.missoes   as eco_missoes
import economia.ranking_global as eco_ranking
import comandos.ajuda     as cmd_ajuda
import promocoes.steam    as promo_steam
import promocoes.epic     as promo_epic
import promocoes.comandos as promo_cmds
import eventos.gartic     as ev_gartic
import eventos.servidor   as ev_servidor
import comandos.config_gartic as cmd_gartic
from economia.loja_canvas import carregar_skins_essenciais
from minigames.impostor.jogo import iniciar_jogo, LobbyView, criar_embed_lobby
from minigames.termo.termo import registrar as registrar_termo
from minigames.truco.jogo import iniciar_truco, LobbyTrucoView, criar_embed_lobby_truco
from economia.moedas import adicionar_coins, COINS_MINIGAME, get_ou_criar_carteira, get_ou_criar_perfil_servidor
from economia.premium import ativar_premium
from promocoes.limpeza import limpar_tabela_promos

stripe.api_key = os.getenv("STRIPE_API_KEY")

# ── Bot ───────────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members         = True
intents.voice_states    = True  # necessário para check de voz

bot = commands.Bot(command_prefix="r!", intents=intents, application_id=1489619045115494461)

partidas = {}

# Exposto para o servidor Flask da API usar
bot_instance = None

# Registra todos os módulos
eco_cmds.registrar(bot)
eco_perfil.registrar(bot)
eco_moedas.registrar(bot)
eco_loja.registrar(bot)
eco_missoes.registrar(bot)
cmd_ajuda.registrar(bot)
promo_steam.registrar_tasks(bot)
promo_epic.registrar_tasks(bot)
promo_cmds.registrar(bot)
ev_gartic.registrar(bot)
ev_servidor.registrar(bot)
cmd_gartic.registrar(bot)
registrar_termo(bot)
reg_blackjack(bot)
eco_ranking.registrar(bot)
steam_perfil.registrar(bot)
steam_conquistas.registrar_task(bot)
wl_cmd.registrar(bot)
wl_monitor.registrar_task(bot)

# ── Task: limpar partidas antigas ─────────────────────────────────────────────
@tasks.loop(hours=6)
async def limpar_partidas():
    try:
        rows = await database.db_select("partidas_processadas")
        if len(rows) > 1000:
            # Mantém só os 500 mais recentes por guild
            guilds = set(r["guild_id"] for r in rows)
            for gid in guilds:
                guild_rows = [r for r in rows if r["guild_id"] == gid]
                if len(guild_rows) > 500:
                    for r in guild_rows[500:]:
                        await database.db_delete("partidas_processadas",
                            {"mensagem_id": r["mensagem_id"], "guild_id": gid})
    except Exception as e:
        print(f"Erro limpar_partidas: {e}")

# ── Task: Requisiçao API / Dashboard  ─────────────────────────────────────────────
@tasks.loop(minutes=14)
async def keep_alive_api():
    import aiohttp
    try:
        async with aiohttp.ClientSession() as s:
            await s.get("https://rogerinho-api.onrender.com/health", timeout=aiohttp.ClientTimeout(total=10))
    except Exception:
        pass

# ── Assinatura do Premium ─────────────────────────────────────────────

@bot.tree.command(name="premium", description="Adquira o Rogerinho Pro para este servidor")
async def premium(interaction: discord.Interaction):
    guild_id = str(interaction.guild_id)

    try:
        checkout_session = stripe.checkout.Session.create(
           line_items=[{"price": os.getenv("STRIPE_PRICE_ID"), "quantity": 1}],
           mode="subscription",
           client_reference_id=guild_id,
           success_url=os.getenv("STRIPE_SUCCESS_URL", "https://rogerinho-bot.vercel.app/sucesso.html"),
           cancel_url=os.getenv("STRIPE_CANCEL_URL",   "https://rogerinho-bot.vercel.app/#precos"),
           metadata={"guild_id": guild_id},
           subscription_data={"metadata": {"guild_id": guild_id}}
        )
        

        # ── Embed principal ────────────────────────────────────────────────────
        embed = discord.Embed(
            title="👑  Rogerinho Pro",
            description=(
                "### Leve seu servidor para outro nível\n"
                "Por apenas **R$ 4,99/mês**, desbloqueie ferramentas exclusivas que transformam "
                "a experiência da sua comunidade.\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "**✅ Incluso no Rogerinho Pro:**\n"
                                "・🎮 **Contagem automática do Gartic**\n"
                "　Pontos computados em tempo real sem intervenção\n\n"
                "・📊 **Gestão manual de pontos**\n"
                "　`r!set-pts @usuário +/-X` — controle total do ranking\n\n"
                "・🔄 **Reset de temporada**\n"
                "　`r!resetar` — recomeça o ranking quando quiser\n\n"
                "・⚡ **Suporte prioritário** via servidor de suporte\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "🔒 Pagamento 100% seguro via **Stripe**\n"
                "📅 Cancele a qualquer momento, sem fidelidade"
            ),
            color=0xF59E0B
        )
        embed.add_field(
            name="💳  Valor",
            value="~~R$ 9,99~~ **R$ 4,99 / mês**\n`Oferta de lançamento`",
            inline=True
        )
        embed.add_field(
            name="📦  Ativação",
            value="Instantânea\nAssim que o pagamento for confirmado",
            inline=True
        )
        embed.add_field(
            name="🖥️  Servidor",
            value=f"`{interaction.guild.name}`\nO Pro é ativado aqui automaticamente",
            inline=True
        )
        if interaction.guild.icon:
            embed.set_thumbnail(url=interaction.guild.icon.url)
        embed.set_footer(text="Rogerinho Pro • Pagamento processado pelo Stripe")

        # ── Botões ─────────────────────────────────────────────────────────────
        view = discord.ui.View()
        view.add_item(discord.ui.Button(
            label="👑  Assinar por R$ 4,99/mês",
            url=checkout_session.url,
            style=discord.ButtonStyle.link,
            emoji="✨"
        ))
        view.add_item(discord.ui.Button(
            label="Ver todos os benefícios",
            url=os.getenv("SITE_URL", "https://rogerinho-bot.vercel.app/#precos"),
            style=discord.ButtonStyle.link,
            emoji="🌐"
        ))

        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    except stripe.error.StripeError as e:
        await interaction.response.send_message(
            f"❌ Erro ao gerar link de pagamento: `{e.user_message}`\nTente novamente em instantes.",
            ephemeral=True
        )
    except Exception as e:
        await interaction.response.send_message(
            f"❌ Erro inesperado: `{e}`",
            ephemeral=True
        )

# ── Task: expirar cargos temporários ─────────────────────────────────────────
@tasks.loop(minutes=10)
async def check_itens_expirados():
    import time
    try:
        rows = await database.db_select("itens_ativos")
        agora = int(time.time())
        for row in rows:
            if int(row["expira_em"]) <= agora:
                if row["tipo"] == "cargo":
                    try:
                        guild  = bot.get_guild(int(row["guild_id"]))
                        membro = guild.get_member(int(row["user_id"])) if guild else None
                        cargo  = guild.get_role(int(row["valor"])) if guild else None
                        if membro and cargo:
                            await membro.remove_roles(cargo)
                    except Exception as e:
                        print(f"Erro remover cargo: {e}")
                await database.db_delete("itens_ativos", {"id": row["id"]})
    except Exception as e:
        print(f"Erro check_itens_expirados: {e}")


# ── Slash: /idioma ────────────────────────────────────────────────────────────
@bot.tree.command(name="idioma", description="Configura o idioma do bot no servidor")
@app_commands.choices(escolha=[
    app_commands.Choice(name="Português (Brasil)", value="pt"),
    app_commands.Choice(name="English",            value="en")
])
@app_commands.checks.has_permissions(administrator=True)
async def idioma_slash(interaction: discord.Interaction, escolha: app_commands.Choice[str]):
    guild_id = str(interaction.guild_id)
    await database.db_insert("config_canais",
        {"guild_id": guild_id, "idioma": escolha.value}, upsert=True)
    await interaction.response.send_message(TEXTOS[escolha.value]["idioma_alterado"])

@idioma_slash.error
async def idioma_slash_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.errors.MissingPermissions):
        await interaction.response.send_message(
            await t(interaction.guild_id, "permissao_negada"), ephemeral=True)

# ── Slash: /iniciar ───────────────────────────────────────────────────────────
@bot.tree.command(name="iniciar", description="Inicia um jogo")
@app_commands.describe(
    modo="Modo do jogo",
    tipo_truco="Tipo do Truco (apenas para Truco)",
    formato="Formato da partida (apenas para Truco)"
)
@app_commands.choices(
    modo=[
        app_commands.Choice(name="Impostor", value="impostor"),
        app_commands.Choice(name="Termo",    value="termo"),
        app_commands.Choice(name="Truco",    value="truco"),
    ],
    tipo_truco=[
        app_commands.Choice(name="Paulista 🟡", value="paulista"),
        app_commands.Choice(name="Mineiro 🔵",  value="mineiro"),
    ],
    formato=[
        app_commands.Choice(name="1x1", value="1x1"),
        app_commands.Choice(name="2x2", value="2x2"),
    ]
)
async def iniciar(
    interaction: discord.Interaction,
    modo: app_commands.Choice[str],
    tipo_truco: app_commands.Choice[str] = None,
    formato: app_commands.Choice[str] = None
):
    guild_id = str(interaction.guild_id)

    if modo.value == "termo":
        await interaction.response.send_message(
            f"Use `r!termo <tamanho>` para jogar o Termo!\n"
            f"Ex: `r!termo 5` para palavra de 5 letras", ephemeral=True
        )
        return

    # ── Impostor ───────────────────────────────────────────────────────────────
    elif modo.value == "impostor":
        key = (interaction.guild.id, interaction.channel.id)
        if key in partidas:
            await interaction.response.send_message(await t(guild_id,"jogo_ja_existe"), ephemeral=True)
            return
        partidas[key] = {"jogadores": []}
        view  = LobbyView(key, partidas)
        embed = criar_embed_lobby([])
        await interaction.response.send_message(embed=embed, view=view)
        asyncio.create_task(_rodar_lobby_impostor(interaction, key, guild_id))

    # ── Truco ──────────────────────────────────────────────────────────────────
    elif modo.value == "truco":
        if tipo_truco is None or formato is None:
            await interaction.response.send_message(
                "❌ Para o Truco você precisa escolher o **tipo** (Paulista/Mineiro) e o **formato** (1x1/2x2)!",
                ephemeral=True
            )
            return
        key   = (interaction.guild.id, interaction.channel.id)
        if key in partidas:
            await interaction.response.send_message("❌ Já existe uma partida neste canal!", ephemeral=True)
            return
        tipo  = tipo_truco.value
        fmt   = formato.value
        max_j = 2 if fmt == "1x1" else 4
        partidas[key] = {"jogadores": [], "tipo": tipo, "formato": fmt}
        view  = LobbyTrucoView(key, partidas, tipo, fmt)
        embed = criar_embed_lobby_truco([], tipo, fmt)
        await interaction.response.send_message(embed=embed, view=view)
        asyncio.create_task(_rodar_lobby_truco(interaction, key, tipo, fmt, max_j, guild_id))

    else:
        await interaction.response.send_message(await t(guild_id, "modo_invalido"))


async def _rodar_lobby_impostor(interaction, key, guild_id):
    """Roda o lobby do Impostor em background sem bloquear o event loop."""
    await asyncio.sleep(30)
    if key not in partidas:
        return
    jogadores = partidas[key]["jogadores"]
    if len(jogadores) < 3:
        await interaction.followup.send(await t(guild_id, "jogadores_insuficientes"))
        partidas.pop(key, None)
        return
    await interaction.followup.send((await t(guild_id, "jogo_iniciando")).format(n=len(jogadores)))
    try:
        await iniciar_jogo(interaction.channel, jogadores, guild_id)
        for jogador in jogadores:
            uid = str(jogador.id)
            await get_ou_criar_carteira(uid, jogador.display_name)
            rows_c = await database.db_select("carteira_global", {"user_id": uid})
            if rows_c:
                atual_p = int(rows_c[0].get("partidas_jogadas") or 0)
                await database.db_update("carteira_global",
                    {"user_id": uid}, {"partidas_jogadas": atual_p + 1})
            await adicionar_coins(uid, 15, jogador.display_name)
            from economia.missoes import verificar_missao_partida
            await verificar_missao_partida(uid, guild_id)
    finally:
        partidas.pop(key, None)

async def _rodar_lobby_truco(interaction, key, tipo, fmt, max_j, guild_id):
    """Roda o lobby do Truco em background sem bloquear o event loop."""
    await asyncio.sleep(60)
    if key not in partidas:
        return
    jogadores = partidas.pop(key)["jogadores"]
    if len(jogadores) < max_j:
        await interaction.channel.send(
            f"❌ Jogadores insuficientes para o Truco {fmt}. "
            f"Precisava de {max_j}, entrou {len(jogadores)}."
        )
        return
    await iniciar_truco(interaction.channel, jogadores, tipo, fmt, guild_id)

@bot.command(name="ativar-premium")
@commands.is_owner()
async def comando_ativar_premium(ctx, guild_id: str = None, dias: int = 30):
    alvo_id = guild_id or str(ctx.guild.id)
    try:
        await ativar_premium(alvo_id, dias)
        await ctx.send(f"✅ **Premium Ativado!**\nServidor: `{alvo_id}`\nDuração: `{dias} dias`.")
    except Exception as e:
        await ctx.send(f"❌ Erro ao ativar: {e}")

@bot.command(name="limpar-promos")
@commands.is_owner()
async def comando_limpar_promos(ctx):
    """Limpeza pontual da tabela `promos`: remove entradas de servidores que
    saíram do bot, promoções Steam já encerradas e jogos grátis da Epic que
    já saíram do catálogo atual. Rode isso 1x para zerar o acúmulo antigo —
    daqui pra frente a tabela se mantém limpa sozinha."""
    await ctx.send("🧹 Iniciando limpeza da tabela `promos`... isso pode levar alguns minutos.")
    try:
        removidos_guild, removidos_steam, removidos_epic = await limpar_tabela_promos(bot)
        total = removidos_guild + removidos_steam + removidos_epic
        await ctx.send(
            "✅ **Limpeza concluída!**\n"
            f"- Servidores que saíram: `{removidos_guild}` removidas\n"
            f"- Promoções Steam encerradas: `{removidos_steam}` removidas\n"
            f"- Jogos grátis Epic expirados: `{removidos_epic}` removidos\n"
            f"- **Total: `{total}` linhas removidas**"
        )
    except Exception as e:
        await ctx.send(f"❌ Erro durante a limpeza: {e}")

@bot.command(name="servidores")
@commands.is_owner()
async def servidores(ctx):
    lista = "\n".join([f"{g.name} — `{g.id}`" for g in bot.guilds])
    await ctx.send(f"**Servidores ({len(bot.guilds)}):**\n{lista}")

# ── on_ready ──────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    global bot_instance
    bot_instance = bot
    await database.init_db()
    print(f"✅ Rogerinho Online {VERSAO}")
    print(f"WEBHOOK_SECRET carregado: {os.getenv('STRIPE_WEBHOOK_SECRET')[:8]}...", flush=True)
    carregar_skins_essenciais() 
    if not bot.verificar_promos_pagas.is_running():       bot.verificar_promos_pagas.start()
    if not bot.verificar_epic_gratis.is_running():        bot.verificar_epic_gratis.start()
    if not limpar_partidas.is_running():                  limpar_partidas.start()
    if not check_itens_expirados.is_running():            check_itens_expirados.start()
    if not bot.monitorar_conquistas.is_running():         bot.monitorar_conquistas.start()
    if not bot.monitorar_wishlist.is_running():           bot.monitorar_wishlist.start()
    await bot.change_presence(activity=discord.Game(name=f"r!ajuda || {VERSAO}"))
    try:
        synced = await bot.tree.sync()
        print(f"✅ Sincronizados {len(synced)} comandos de barra.")
    except Exception as e:
        print(f"❌ Erro ao sincronizar: {e}")


bot.run(os.getenv("DISCORD_TOKEN"))