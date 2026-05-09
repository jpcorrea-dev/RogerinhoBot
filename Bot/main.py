import sys
import os
import stripe
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from threading import Thread
from flask import Flask, request, jsonify
app = Flask(__name__)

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
from economia.moedas import adicionar_coins, COINS_MINIGAME, get_ou_criar_carteira
from economia.premium import ativar_premium

stripe.api_key = os.getenv("STRIPE_API_KEY")

# ── Bot ───────────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members         = True
intents.voice_states    = True

bot = commands.Bot(command_prefix="r!", intents=intents, application_id=1489619045115494461)

partidas = {}

# Registra módulos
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
            guilds = set(r["guild_id"] for r in rows)
            for gid in guilds:
                guild_rows = [r for r in rows if r["guild_id"] == gid]
                if len(guild_rows) > 500:
                    for r in guild_rows[500:]:
                        await database.db_delete("partidas_processadas",
                            {"mensagem_id": r["mensagem_id"], "guild_id": gid})
    except Exception as e:
        print(f"Erro limpar_partidas: {e}")

# ── Task: expirar cargos temporários ─────────────────────────────────────────
@tasks.loop(minutes=10)
async def check_itens_expirados():
    import time
    try:
        rows  = await database.db_select("itens_ativos")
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

# ── Slash: /premium ───────────────────────────────────────────────────────────
@bot.tree.command(name="premium", description="Adquira o Rogerinho Pro para este servidor")
async def premium(interaction: discord.Interaction):
    guild_id = str(interaction.guild_id)
    try:
        checkout_session = stripe.checkout.Session.create(
            line_items=[{"price": os.getenv("STRIPE_PRICE_ID"), "quantity": 1}],
            mode="subscription",
            client_reference_id=guild_id,
            success_url=os.getenv("STRIPE_SUCCESS_URL", "https://rogerinho-bot.vercel.app/sucesso"),
            cancel_url=os.getenv("STRIPE_CANCEL_URL",  "https://rogerinho-bot.vercel.app/#precos"),
            metadata={"guild_id": guild_id}
        )
        embed = discord.Embed(
            title=await t(guild_id, "premium_embed_titulo"),
            description=await t(guild_id, "premium_embed_desc"),
            color=0xF59E0B
        )
        view  = discord.ui.View()
        botao = discord.ui.Button(label=await t(guild_id, "botao_assinar"), url=checkout_session.url)
        view.add_item(botao)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"❌ Erro ao gerar link de pagamento: {e}", ephemeral=True)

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
@app_commands.describe(modo="Modo do jogo")
@app_commands.choices(modo=[
    app_commands.Choice(name="Impostor", value="impostor"),
    app_commands.Choice(name="Termo",    value="termo"),
])
async def iniciar(interaction: discord.Interaction, modo: app_commands.Choice[str]):
    from economia.missoes import verificar_missao_partida
    guild_id = str(interaction.guild_id)

    if modo.value == "termo":
        await interaction.response.send_message(
            "Use `r!termo <tamanho>` para jogar o Termo!\nEx: `r!termo 5`",
            ephemeral=True
        )
        return

    if modo.value != "impostor":
        await interaction.response.send_message(await t(guild_id, "modo_invalido"))
        return

    key = (interaction.guild.id, interaction.channel.id)
    if key in partidas:
        await interaction.response.send_message(await t(guild_id, "jogo_ja_existe"), ephemeral=True)
        return

    # Cria lobby e responde ao usuário imediatamente
    partidas[key] = {"jogadores": []}
    view  = LobbyView(key, partidas)
    embed = criar_embed_lobby([])
    await interaction.response.send_message(embed=embed, view=view)

    # ─── Separa o jogo em uma task para não bloquear o handler ───────────────
    async def _rodar_jogo():
        try:
            await asyncio.sleep(30)

            if key not in partidas:
                return

            jogadores = partidas[key]["jogadores"]

            if len(jogadores) < 3:
                await interaction.followup.send(await t(guild_id, "jogadores_insuficientes"))
                return

            await interaction.followup.send(
                (await t(guild_id, "jogo_iniciando")).format(n=len(jogadores))
            )

            await iniciar_jogo(interaction.channel, jogadores, guild_id)

            # Coins e missões para todos que jogaram
            for jogador in jogadores:
                uid = str(jogador.id)
                await get_ou_criar_carteira(uid, guild_id, jogador.display_name)
                rows_c = await database.db_select("carteira", {"user_id": uid, "guild_id": guild_id})
                if rows_c:
                    atual_p = int(rows_c[0].get("partidas_jogadas") or 0)
                    await database.db_update("carteira",
                        {"user_id": uid, "guild_id": guild_id},
                        {"partidas_jogadas": atual_p + 1}
                    )
                await adicionar_coins(uid, guild_id, 15, jogador.display_name)
                await verificar_missao_partida(uid, guild_id)

        except Exception as e:
            print(f"❌ Erro na partida {key}: {e}")
        finally:
            partidas.pop(key, None)

    import asyncio
    asyncio.create_task(_rodar_jogo())

# ── Comando owner: ativar premium manualmente ─────────────────────────────────
@bot.command(name="ativar_premium")
@commands.is_owner()
async def comando_ativar_premium(ctx, guild_id: str = None, dias: int = 30):
    alvo_id = guild_id or str(ctx.guild.id)
    try:
        await ativar_premium(alvo_id, dias)
        await ctx.send(f"✅ **Premium Ativado!**\nServidor: `{alvo_id}`\nDuração: `{dias} dias`.")
    except Exception as e:
        await ctx.send(f"❌ Erro ao ativar: {e}")

# ── Webhook Stripe ────────────────────────────────────────────────────────────
@app.route("/webhook", methods=["POST"])
def stripe_webhook():
    payload    = request.data
    sig_header = request.headers.get("STRIPE_SIGNATURE")

    if not sig_header:
        print("⚠️ Webhook recebido sem assinatura.")
        return jsonify(error="assinatura ausente"), 400

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, os.getenv("STRIPE_WEBHOOK_SECRET")
        )
    except stripe.error.SignatureVerificationError as e:
        print(f"❌ Assinatura inválida no webhook: {e}")
        return jsonify(error="assinatura inválida"), 400
    except Exception as e:
        print(f"❌ Erro inesperado no webhook: {e}")
        return jsonify(error="erro interno"), 500

    if event["type"] == "checkout.session.completed":
        session  = event["data"]["object"]
        guild_id = session.get("client_reference_id")
        print(f"DEBUG webhook — session.id: {session.get('id')} | guild_id: {guild_id}")
        if guild_id:
            bot.loop.create_task(ativar_premium(guild_id, dias=30))
            print(f"✅ Webhook: Premium ativado para {guild_id}")
        else:
            print("⚠️ Webhook: client_reference_id vazio!")

    return {"status": "success"}, 200

def run_webhook():
    app.run(host="0.0.0.0", port=8080)

Thread(target=run_webhook, daemon=True).start()

# ── on_ready ──────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    await database.init_db()
    print("✅ Rogerinho Online v2.0.0!")
    carregar_skins_essenciais()
    if not bot.verificar_promos_pagas.is_running():  bot.verificar_promos_pagas.start()
    if not bot.verificar_epic_gratis.is_running():   bot.verificar_epic_gratis.start()
    if not bot.check_voz.is_running():               bot.check_voz.start()
    if not limpar_partidas.is_running():             limpar_partidas.start()
    if not check_itens_expirados.is_running():       check_itens_expirados.start()
    await bot.change_presence(activity=discord.Game(name="r!ajuda || v2.0.0"))
    try:
        synced = await bot.tree.sync()
        print(f"✅ Sincronizados {len(synced)} comandos de barra.")
    except Exception as e:
        print(f"❌ Erro ao sincronizar: {e}")

bot.run(os.getenv("DISCORD_TOKEN"))
