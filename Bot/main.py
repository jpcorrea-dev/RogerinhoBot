import sys
import asyncio
import stripe
import os
import traceback
import difflib
import aiohttp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from config import VERSAO

import discord
from discord.ext import commands, tasks
from discord import app_commands

from minigames.blackjack import registrar as reg_blackjack

import database
from i18n import t, TEXTOS, invalidar_cache_idioma
from config import BASE_DIR

import steam.perfil      as steam_perfil
import steam.conquistas  as steam_conquistas

import wishlist.wishlist as wl_cmd
import wishlist.monitor  as wl_monitor

import economia.comandos  as eco_cmds
import economia.perfil    as eco_perfil
import economia.moedas    as eco_moedas
import economia.loja      as eco_loja
import loja.comandos      as loja_nova
import economia.missoes   as eco_missoes
import economia.ranking_global as eco_ranking
import economia.ranking_termo_global as eco_ranking_termo
import comandos.ajuda     as cmd_ajuda
import promocoes.steam    as promo_steam
import promocoes.epic     as promo_epic
import promocoes.comandos as promo_cmds
import eventos.gartic     as ev_gartic
import eventos.servidor   as ev_servidor
import eventos.voz        as ev_voz
import comandos.config_gartic as cmd_gartic
from minigames.impostor.jogo import iniciar_jogo, LobbyView, criar_embed_lobby
from minigames.termo.termo import registrar as registrar_termo
from minigames.truco.jogo import iniciar_truco, LobbyTrucoView, criar_embed_lobby_truco
from economia.moedas import adicionar_coins, COINS_MINIGAME, get_ou_criar_carteira, get_ou_criar_perfil_servidor
from economia.premium import ativar_premium
from promocoes.limpeza import limpar_tabela_promos

stripe.api_key = os.getenv("STRIPE_API_KEY")

DASHBOARD_URL     = "https://rogerinho-bot.vercel.app/dashboard.html"
ERRO_WEBHOOK_URL  = os.getenv("ERRO_WEBHOOK_URL")  # webhook de um canal privado (#bot-erros) — opcional

# ── Bot ───────────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members         = True
intents.voice_states    = True  # necessário para check de voz

bot = commands.Bot(command_prefix="r!", intents=intents, application_id=1489619045115494461)

COMANDOS_PERMITIDOS_EM_DM = {"ajuda", "ativar-premium", "limpar-promos", "servidores"}

@bot.check
async def bloquear_comandos_de_prefixo_em_dm(ctx: commands.Context) -> bool:
    if ctx.guild is None and ctx.command and ctx.command.name not in COMANDOS_PERMITIDOS_EM_DM:
        raise commands.NoPrivateMessage()
    return True

partidas = {}

# Exposto para o servidor Flask da API usar
bot_instance = None

# Registra todos os módulos
eco_cmds.registrar(bot)
eco_perfil.registrar(bot)
eco_moedas.registrar(bot)
eco_loja.registrar(bot)
loja_nova.registrar(bot)
eco_missoes.registrar(bot)
cmd_ajuda.registrar(bot)
promo_steam.registrar_tasks(bot)
promo_epic.registrar_tasks(bot)
promo_cmds.registrar(bot)
ev_gartic.registrar(bot)
ev_servidor.registrar(bot)
ev_voz.registrar_task(bot)
cmd_gartic.registrar(bot)
registrar_termo(bot)
reg_blackjack(bot)
eco_ranking.registrar(bot)
eco_ranking_termo.registrar(bot)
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
@app_commands.guild_only()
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


# ── Slash: /idioma ────────────────────────────────────────────────────────────
@bot.tree.command(name="idioma", description="Configura o idioma do bot no servidor")
@app_commands.guild_only()
@app_commands.choices(escolha=[
    app_commands.Choice(name="Português (Brasil)", value="pt"),
    app_commands.Choice(name="English",            value="en")
])
@app_commands.checks.has_permissions(administrator=True)
async def idioma_slash(interaction: discord.Interaction, escolha: app_commands.Choice[str]):
    guild_id = str(interaction.guild_id)
    await database.db_insert("config_canais",
        {"guild_id": guild_id, "idioma": escolha.value}, upsert=True)
    invalidar_cache_idioma(guild_id)  
    await interaction.response.send_message(TEXTOS[escolha.value]["idioma_alterado"])

@idioma_slash.error
async def idioma_slash_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.errors.MissingPermissions):
        await interaction.response.send_message(
            await t(interaction.guild_id, "permissao_negada"), ephemeral=True)

# ── Slash: /iniciar ───────────────────────────────────────────────────────────
@bot.tree.command(name="iniciar", description="Inicia um jogo")
@app_commands.guild_only()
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
    asyncio.create_task(_avisar_webhook_online())
    if not bot.verificar_promos_pagas.is_running():       bot.verificar_promos_pagas.start()
    if not bot.verificar_epic_gratis.is_running():        bot.verificar_epic_gratis.start()
    if not limpar_partidas.is_running():                  limpar_partidas.start()
    if not bot.monitorar_conquistas.is_running():         bot.monitorar_conquistas.start()
    if not bot.monitorar_wishlist.is_running():           bot.monitorar_wishlist.start()
    if not bot.loja_publicar_produtos_pendentes.is_running(): bot.loja_publicar_produtos_pendentes.start()
    if not bot.loja_expirar_pedidos_pendentes.is_running():   bot.loja_expirar_pedidos_pendentes.start()
    if not bot.loja_atualizar_anuncios_estoque.is_running():  bot.loja_atualizar_anuncios_estoque.start()
    await bot.loja_registrar_views_persistentes()
    await bot.change_presence(activity=discord.Game(name=f"r!ajuda || {VERSAO}"))
    try:
        synced = await bot.tree.sync()
        print(f"✅ Sincronizados {len(synced)} comandos de barra.")
    except Exception as e:
        print(f"❌ Erro ao sincronizar: {e}")


async def _avisar_webhook_online():
    if not ERRO_WEBHOOK_URL:
        return
    try:
        async with aiohttp.ClientSession() as session:
            resp = await session.post(ERRO_WEBHOOK_URL, json={
                "content": f"✅ Rogerinho **{VERSAO}** online — log de erros conectado certinho."
            })
            if resp.status not in (200, 204):
                print(f"⚠️ ERRO_WEBHOOK_URL configurado, mas respondeu status {resp.status} — confira se a URL está certa.", flush=True)
    except Exception as e:
        print(f"⚠️ ERRO_WEBHOOK_URL configurado, mas não consegui conectar: {e}", flush=True)


async def _logar_erro_webhook(ctx: commands.Context, error: Exception):
    """Manda o traceback pro canal privado de erros, se ERRO_WEBHOOK_URL
    estiver configurado — pra pegar problema antes de alguém reclamar."""
    if not ERRO_WEBHOOK_URL:
        return
    tb = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    servidor = f"{ctx.guild.name} (`{ctx.guild.id}`)" if ctx.guild else "DM"
    conteudo = (
        f"❌ **Erro em `{ctx.command}`**\n"
        f"Servidor: {servidor}\n"
        f"Usuário: {ctx.author} (`{ctx.author.id}`)\n"
        f"```py\n{tb[-1500:]}\n```"
    )[:1990]
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(ERRO_WEBHOOK_URL, json={"content": conteudo})
    except Exception as e:
        print(f"⚠️ Não consegui mandar o erro pro webhook: {e}", flush=True)


@bot.event
async def on_command_error(ctx: commands.Context, error: Exception):
    error = getattr(error, "original", error)

    if isinstance(error, commands.CommandNotFound):
        # Sugere o comando mais parecido em vez de ficar mudo (ex: r!termos -> r!termo)
        nome_digitado = ctx.message.content.split()[0][len(bot.command_prefix):].lower()
        nomes_validos = [c.name for c in bot.commands if not c.hidden]
        sugestao = difflib.get_close_matches(nome_digitado, nomes_validos, n=1, cutoff=0.6)
        if sugestao:
            await ctx.send(
                f"❓ O comando `{bot.command_prefix}{nome_digitado}` não existe. "
                f"Você quis dizer `{bot.command_prefix}{sugestao[0]}`?",
                delete_after=10,
            )
        return

    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send(f"⏳ Calma! Tente de novo em {error.retry_after:.1f}s.", delete_after=5)
        return

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(
            f"⚠️ Faltou informar `{error.param.name}`. Digite `r!ajuda` pra ver como usar.",
            delete_after=8,
        )
        return

    if isinstance(error, (commands.BadArgument, commands.BadUnionArgument, commands.ArgumentParsingError)):
        await ctx.send(
            "⚠️ Um dos valores que você digitou não é válido pra esse comando. "
            "Digite `r!ajuda` pra ver como usar.",
            delete_after=8,
        )
        return

    if isinstance(error, (commands.MissingPermissions, commands.BotMissingPermissions)):
        await ctx.send("🚫 Você (ou eu) não tem permissão pra isso.", delete_after=6)
        return

    if isinstance(error, commands.NoPrivateMessage):
        await ctx.send("❌ Esse comando só funciona dentro de um servidor, não aqui no privado.", delete_after=8)
        return

    if isinstance(error, commands.CheckFailure):
        return  # falha de check silenciosa (ex: comando só p/ admin) — não precisa poluir o chat

    # Qualquer outra coisa é erro de verdade — loga pra staff olhar depois
    print(f"❌ Erro não tratado em {ctx.command}: {error}", flush=True)
    traceback.print_exception(type(error), error, error.__traceback__)
    await _logar_erro_webhook(ctx, error)
    try:
        await ctx.send("❌ Deu ruim aqui do meu lado — já registrei o erro pra staff dar uma olhada.", delete_after=8)
    except Exception:
        pass


@bot.event
async def on_guild_join(guild: discord.Guild):
    """Checklist rápido pro dono do servidor quando o bot entra — a maior
    parte da configuração fica bem mais fácil pelo painel do que por comando."""
    embed = discord.Embed(
        title="👋 Valeu por me adicionar!",
        description=(
            "Eu sou o Rogerinho! Um checklist rápido pra começar:\n\n"
            "1️⃣ Configure os canais de promoção (Steam/Epic) e boas-vindas pelo painel\n"
            "2️⃣ Quer vender algo no servidor? Dá uma olhada em `r!loja`\n"
            "3️⃣ Veja todos os comandos com `r!ajuda`"
        ),
        color=0x5865F2,
    )
    embed.add_field(name="🌐 Painel de configuração", value=DASHBOARD_URL, inline=False)
    embed.set_footer(text="Rogerinho")

    destino = guild.owner
    if destino is None:
        try:
            destino = await guild.fetch_owner()
        except Exception:
            destino = None
    if destino:
        try:
            await destino.send(embed=embed)
            return
        except discord.Forbidden:
            pass  # DM fechada — cai no fallback abaixo

    # Sem DM disponível: manda no primeiro canal de texto onde o bot pode falar
    for canal in guild.text_channels:
        perms = canal.permissions_for(guild.me)
        if perms.send_messages:
            try:
                await canal.send(embed=embed)
            except Exception:
                pass
            break


bot.run(os.getenv("DISCORD_TOKEN"))