import discord
import random
import time
from discord.ext import commands, tasks
import database
from i18n import t

TRABALHAR_COOLDOWN = 4 * 3600
COINS_MINIGAME     = 15
COINS_VOZ_POR_MIN  = 0.2
VOZ_CHECK_INTERVAL = 5  # minutos

# ── Carteira Global ────────────────────────────────────────────────────────────

async def get_ou_criar_carteira(user_id: str, nome: str = ""):
    row = await database.get_carteira_global(user_id)
    if not row:
        await database.db_insert("carteira_global", {
            "user_id":          user_id,
            "nome":             nome or None,
            "coins":            0,
            "trabalhar_ultimo": 0,
            "partidas_jogadas": 0,
        }, upsert=True)
        row = await database.get_carteira_global(user_id)
    elif nome and row.get("nome") != nome:
        # Atualiza o nome se mudou (nickname do Discord pode mudar)
        await database.db_update("carteira_global",
            {"user_id": user_id},
            {"nome": nome}
        )
        row["nome"] = nome
    return row

async def adicionar_coins(user_id: str, quantidade: int, nome: str = ""):
    """Incremento atômico na carteira global. Usa RPC se disponível."""
    await get_ou_criar_carteira(user_id, nome)

    session = await database.get_session()
    try:
        async with session.post(
            f"{database.SUPABASE_URL}/rest/v1/rpc/incrementar_coins_global",
            json={"p_user_id": user_id, "p_quantidade": quantidade}
        ) as resp:
            if resp.status == 200:
                return
    except Exception:
        pass

    # Fallback se a RPC não existir
    rows = await database.db_select("carteira_global", {"user_id": user_id})
    if rows:
        atual = int(rows[0].get("coins", 0))
        await database.db_update("carteira_global",
            {"user_id": user_id},
            {"coins": atual + quantidade}
        )

# ── Perfil por Servidor (boost de pontos) ─────────────────────────────────────

async def get_ou_criar_perfil_servidor(user_id: str, guild_id: str):
    """Retorna (ou cria) o perfil do usuário neste servidor."""
    row = await database.get_perfil_servidor(user_id, guild_id)
    if not row:
        await database.db_insert("perfil_servidor", {
            "user_id":      user_id,
            "guild_id":     guild_id,
            "titulo":       None,
            "boost_expira": 0,
            "boost_valor":  None,
        }, upsert=True)
        row = await database.get_perfil_servidor(user_id, guild_id)
    return row

async def tem_boost_pontos(user_id: str, guild_id: str):
    """Retorna (multiplicador, alvo) se boost de pontos ativo neste servidor, ou (1, None)."""
    row = await database.get_perfil_servidor(user_id, guild_id)
    if not row:
        return 1, None
    if int(row.get("boost_expira", 0)) <= int(time.time()):
        return 1, None
    valor = row.get("boost_valor") or "2x_pontos"
    try:
        mult_str, alvo = valor.split("x_")
        return int(mult_str), alvo
    except Exception:
        return 2, "pontos"

# ── Missões ────────────────────────────────────────────────────────────────────

async def atualizar_missao(user_id: str, guild_id: str, campo: str, valor):
    from datetime import date
    hoje = str(date.today())
    row  = await database.get_missoes(user_id, guild_id)

    if not row:
        await database.db_insert("missoes_progresso", {
            "user_id": user_id, "guild_id": guild_id, "data": hoje,
            "jogou_partida": False, "usou_trabalhar": False,
            "minutos_voz": 0, "pontos_dia": 0, "coins_recebidas": False
        }, upsert=True)
    elif row.get("data") != hoje:
        await database.db_update("missoes_progresso",
            {"user_id": user_id, "guild_id": guild_id},
            {"data": hoje, "jogou_partida": False, "usou_trabalhar": False,
             "minutos_voz": 0, "pontos_dia": 0, "coins_recebidas": False}
        )

    await database.db_update("missoes_progresso",
        {"user_id": user_id, "guild_id": guild_id},
        {campo: valor}
    )

async def atualizar_missao_voz(user_id: str, guild_id: str, minutos: int):
    from datetime import date
    hoje = str(date.today())
    row  = await database.get_missoes(user_id, guild_id)

    if not row:
        await database.db_insert("missoes_progresso", {
            "user_id": user_id, "guild_id": guild_id, "data": hoje,
            "jogou_partida": False, "usou_trabalhar": False,
            "minutos_voz": minutos, "pontos_dia": 0, "coins_recebidas": False
        }, upsert=True)
        return

    if row.get("data") != hoje:
        await database.db_update("missoes_progresso",
            {"user_id": user_id, "guild_id": guild_id},
            {"data": hoje, "minutos_voz": minutos, "jogou_partida": False,
             "usou_trabalhar": False, "pontos_dia": 0, "coins_recebidas": False}
        )
        return

    atual = int(row.get("minutos_voz", 0))
    await database.db_update("missoes_progresso",
        {"user_id": user_id, "guild_id": guild_id},
        {"minutos_voz": atual + minutos}
    )

# ── Comandos ───────────────────────────────────────────────────────────────────

def registrar(bot):

    @bot.command(name="trabalhar")
    async def trabalhar(ctx):
        user_id  = str(ctx.author.id)
        guild_id = str(ctx.guild.id)
        nome     = ctx.author.display_name

        row   = await get_ou_criar_carteira(user_id, nome)
        agora = int(time.time())
        diferenca = agora - int(row.get("trabalhar_ultimo", 0))

        if diferenca < TRABALHAR_COOLDOWN:
            restante = TRABALHAR_COOLDOWN - diferenca
            horas    = restante // 3600
            minutos  = (restante % 3600) // 60
            tempo    = f"{horas}h {minutos}min" if horas > 0 else f"{minutos}min"
            await ctx.send((await t(guild_id, "trabalhar_cooldown")).format(tempo=tempo))
            return

        coins = random.randint(10, 40)

        await database.db_update("carteira_global",
            {"user_id": user_id},
            {"coins": row.get("coins", 0) + coins, "trabalhar_ultimo": agora}
        )
        await atualizar_missao(user_id, guild_id, "usou_trabalhar", True)
        await ctx.send((await t(guild_id, "trabalhar_sucesso")).format(coins=coins))

    # Task: Roger Coins por tempo em canal de voz
    @tasks.loop(minutes=VOZ_CHECK_INTERVAL)
    async def check_voz():
        for guild in bot.guilds:
            guild_id = str(guild.id)
            for canal in guild.voice_channels:
                for membro in canal.members:
                    if membro.bot:
                        continue
                    user_id = str(membro.id)
                    coins   = int(COINS_VOZ_POR_MIN * VOZ_CHECK_INTERVAL)
                    if coins > 0:
                        await adicionar_coins(user_id, coins, membro.display_name)
                        await atualizar_missao_voz(user_id, guild_id, VOZ_CHECK_INTERVAL)

    bot.check_voz = check_voz