import sys
import os
import stripe
import secrets
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from threading import Thread
from flask import Flask, request, jsonify
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", secrets.token_hex(32))
app.config["SESSION_COOKIE_SAMESITE"] = "None"
app.config["SESSION_COOKIE_SECURE"]   = True
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = 86400 * 7

from auth import auth_bp
from dashboard_api import api_bp
app.register_blueprint(auth_bp)
app.register_blueprint(api_bp)

# CORS para o frontend Vercel
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"]  = "https://rogerinho-bot.vercel.app"
    response.headers["Access-Control-Allow-Credentials"] = "true"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET,POST,PATCH,DELETE,OPTIONS"
    return response

import discord
from discord.ext import commands, tasks
from discord import app_commands

import database
from i18n import t, TEXTOS
from config import BASE_DIR

import economia.comandos  as eco_cmds
import economia.perfil    as eco_perfil
import economia.moedas    as eco_moedas
import economia.loja      as eco_loja
import economia.missoes   as eco_missoes
import comandos.ajuda     as cmd_ajuda
import promocoes.steam    as promo_steam
import promocoes.epic     as promo_epic
import promocoes.comandos as promo_cmds
import eventos.gartic     as ev_gartic
import eventos.servidor   as ev_servidor
import comandos.config_gartic as cmd_gartic
import comandos.skin_loja     as cmd_skin
from economia.loja_canvas import carregar_skins_essenciais
from minigames.impostor.jogo import iniciar_jogo, LobbyView, criar_embed_lobby
from minigames.termo.termo import registrar as registrar_termo
from minigames.truco.jogo import iniciar_truco, LobbyTrucoView, criar_embed_lobby_truco
from economia.moedas import adicionar_coins, COINS_MINIGAME, get_ou_criar_carteira, get_ou_criar_perfil_servidor
from economia.premium import ativar_premium

stripe.api_key = os.getenv("STRIPE_API_KEY")

# ── Bot ───────────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members         = True
intents.voice_states    = True  # necessário para check de voz

bot = commands.Bot(command_prefix="r!", intents=intents, application_id=1489619045115494461)

partidas = {}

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
cmd_skin.registrar(bot)
registrar_termo(bot)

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
                "・🃏 **Skins exclusivas** para a loja do servidor\n"
                "　`/skin-loja` — Arcade, Praia, CatKawaii, Gótico, Cyberpunk\n\n"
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
    import asyncio
    from economia.moedas import adicionar_coins
    from economia.missoes import verificar_missao_partida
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
        await asyncio.sleep(30)

        if key not in partidas: return
        jogadores = partidas[key]["jogadores"]

        if len(jogadores) < 3:
            await interaction.followup.send(await t(guild_id,"jogadores_insuficientes"))
            partidas.pop(key, None)
            return

        await interaction.followup.send((await t(guild_id,"jogo_iniciando")).format(n=len(jogadores)))
        try:
            await iniciar_jogo(interaction.channel, jogadores, guild_id)
            for jogador in jogadores:
                uid = str(jogador.id)
                await get_ou_criar_carteira(uid, jogador.display_name)

                rows_c = await database.db_select("carteira_global", {"user_id": uid})
                if rows_c:
                    atual_p = int(rows_c[0].get("partidas_jogadas") or 0)
                    await database.db_update("carteira_global",
                        {"user_id": uid},
                        {"partidas_jogadas": atual_p + 1})
                    print(f"Partida registrada para {jogador.display_name}: {atual_p + 1}")

                await adicionar_coins(uid, 15, jogador.display_name)
                await verificar_missao_partida(uid, guild_id)
        finally:
            partidas.pop(key, None)

    # ── Truco ──────────────────────────────────────────────────────────────────
    elif modo.value == "truco":
        if tipo_truco is None or formato is None:
            await interaction.response.send_message(
                "❌ Para o Truco você precisa escolher o **tipo** (Paulista/Mineiro) e o **formato** (1x1/2x2)!",
                ephemeral=True
            )
            return

        key = (interaction.guild.id, interaction.channel.id)
        if key in partidas:
            await interaction.response.send_message("❌ Já existe uma partida neste canal!", ephemeral=True)
            return

        tipo  = tipo_truco.value   # 'paulista' ou 'mineiro'
        fmt   = formato.value      # '1x1' ou '2x2'
        max_j = 2 if fmt == "1x1" else 4

        partidas[key] = {"jogadores": [], "tipo": tipo, "formato": fmt}
        view  = LobbyTrucoView(key, partidas, tipo, fmt)
        embed = criar_embed_lobby_truco([], tipo, fmt)
        await interaction.response.send_message(embed=embed, view=view)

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

    else:
        await interaction.response.send_message(await t(guild_id, "modo_invalido"))


@bot.command(name="ativar_premium")
@commands.is_owner() 
async def comando_ativar_premium(ctx, guild_id: str = None, dias: int = 30):
    # Se você não passar um ID, ele usa o ID do servidor atual
    alvo_id = guild_id or str(ctx.guild.id)
    
    try:
        # Aqui chamamos a função que você já tem no seu arquivo
        await ativar_premium(alvo_id, dias) 
        await ctx.send(f"✅ **Premium Ativado!**\nServidor: `{alvo_id}`\nDuração: `{dias} dias`.")
    except Exception as e:
        await ctx.send(f"❌ Erro ao ativar: {e}")

@bot.command(name="servidores")
@commands.is_owner()
async def servidores(ctx):
    lista = "\n".join([f"{g.name} — `{g.id}`" for g in bot.guilds])
    await ctx.send(f"**Servidores ({len(bot.guilds)}):**\n{lista}")

# --- LOGICA DO WEBHOOK 
@app.route('/')
def index():
    return jsonify(status='ok', bot='Rogerinho v2.1.0'), 200

@app.route('/health')
def health():
    return jsonify(status='ok'), 200

@app.route('/webhook', methods=['POST', 'GET'])
def stripe_webhook():
    if request.method == 'GET':
        return jsonify(status="ok"), 200

    payload    = request.data
    sig_header = request.headers.get('Stripe-Signature')

    if not sig_header:
        return jsonify(error="assinatura ausente"), 400

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, os.getenv("STRIPE_WEBHOOK_SECRET")
        )
    except stripe.error.SignatureVerificationError as e:
        print(f"❌ Assinatura inválida: {e}", flush=True)
        return jsonify(success=False, error=str(e)), 400
    except Exception as e:
        print(f"❌ Erro inesperado no webhook: {e}", flush=True)
        return jsonify(success=False, error=str(e)), 400

    if event['type'] == 'checkout.session.completed':
        session  = event['data']['object']
        guild_id = session['client_reference_id'] if 'client_reference_id' in session else None
        print(f"DEBUG: Session id -> {session['id']}", flush=True)
        print(f"DEBUG: Guild ID  -> {guild_id}", flush=True)
        if guild_id:
            bot.loop.create_task(ativar_premium(guild_id, dias=30))
            print(f"✅ Webhook: Premium ativado para {guild_id}", flush=True)
        else:
            print("⚠️ Webhook: client_reference_id VAZIO!", flush=True)

    elif event['type'] == 'invoice.payment_succeeded':
        invoice  = event['data']['object']
        billing  = invoice['billing_reason'] if 'billing_reason' in invoice else None
        if billing == "subscription_cycle":
            metadata = invoice['metadata'] if 'metadata' in invoice else {}
            guild_id = metadata['guild_id'] if 'guild_id' in metadata else None
            if not guild_id:
                sub_id = invoice['subscription'] if 'subscription' in invoice else None
                if sub_id:
                    sub      = stripe.Subscription.retrieve(sub_id)
                    meta2    = sub['metadata'] if 'metadata' in sub else {}
                    guild_id = meta2['guild_id'] if 'guild_id' in meta2 else None
            if guild_id:
                bot.loop.create_task(ativar_premium(guild_id, dias=30))
                print(f"✅ Renovação: Premium renovado para {guild_id}", flush=True)
            else:
                print("⚠️ Renovação: guild_id não encontrado!", flush=True)

    return {'status': 'success'}, 200
            
def run_webhook():
    # Roda o Flask na porta 8080 exigida pela Discloud
    app.run(host='0.0.0.0', port=8080)

# Inicia o Webhook em paralelo ao Bot
t = Thread(target=run_webhook, daemon=True)
t.start()


# ── on_ready ──────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    await database.init_db()
    print("✅ Rogerinho Online v2.1.0!")
    print(f"WEBHOOK_SECRET carregado: {os.getenv('STRIPE_WEBHOOK_SECRET')[:8]}...", flush=True)
    carregar_skins_essenciais() 
    if not bot.verificar_promos_pagas.is_running():       bot.verificar_promos_pagas.start()
    if not bot.verificar_epic_gratis.is_running():        bot.verificar_epic_gratis.start()
    if not bot.check_voz.is_running():                    bot.check_voz.start()
    if not limpar_partidas.is_running():                  limpar_partidas.start()
    if not check_itens_expirados.is_running():            check_itens_expirados.start()
    await bot.change_presence(activity=discord.Game(name="r!ajuda || v2.1.0"))
    try:
        synced = await bot.tree.sync()
        print(f"✅ Sincronizados {len(synced)} comandos de barra.")
    except Exception as e:
        print(f"❌ Erro ao sincronizar: {e}")


bot.run(os.getenv("DISCORD_TOKEN"))