import discord
import asyncio
import random
import json
import os
import unicodedata
from discord.ext import commands
import database
from i18n import t
from economia.moedas import adicionar_coins, get_ou_criar_carteira
from minigames.termo.termo_canvas import gerar_frame, animar_revelacao
from economia.hall import atualizar_hall_da_fama
from utils.emojis import emoji
from utils.emojis import emoji, reagir

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Carrega banco de palavras ──────────────────────────────────────────────────
with open(os.path.join(BASE_DIR, "termo_palavras.json"), "r", encoding="utf-8") as f:
    BANCO_PALAVRAS = json.load(f)

MAX_TENTATIVAS = 6

# Pontos e coins por tamanho de palavra
RECOMPENSAS = {
    4:  {"pontos": 1,  "coins": 1},
    5:  {"pontos": 2,  "coins": 4},
    6:  {"pontos": 3,  "coins": 8},
    7:  {"pontos": 4,  "coins": 11},
    8:  {"pontos": 5,  "coins": 15},
    9:  {"pontos": 6,  "coins": 18},
    10: {"pontos": 7,  "coins": 20},
}

# Multiplicador de bônus por tentativa
BONUS_TENTATIVAS = {
    1: 5.0,
    2: 4.0,
    3: 3.0,
    4: 2.0
}

# Partidas ativas: {(guild_id, user_id): estado}
partidas_termo = {}

def normalizar(texto: str) -> str:
    """Remove acentos para comparação."""
    return ''.join(
        c for c in unicodedata.normalize('NFD', texto.lower())
        if unicodedata.category(c) != 'Mn'
    )

def avaliar_tentativa(chute: str, palavra: str) -> list:
    """
    Retorna lista de dicts com letra e estado.
    estado: 'verde', 'amarelo', 'cinza'
    """
    chute_norm   = normalizar(chute)
    palavra_norm = normalizar(palavra)
    n            = len(palavra_norm)
    resultado    = [{"letra": chute[i], "estado": "cinza"} for i in range(n)]
    usado        = [False] * n

    # Primeiro passo: verdes
    for i in range(n):
        if chute_norm[i] == palavra_norm[i]:
            resultado[i]["estado"] = "verde"
            usado[i] = True

    # Segundo passo: amarelos
    for i in range(n):
        if resultado[i]["estado"] == "verde":
            continue
        for j in range(n):
            if not usado[j] and chute_norm[i] == palavra_norm[j]:
                resultado[i]["estado"] = "amarelo"
                usado[j] = True
                break

    return resultado

def registrar(bot):

    async def enviar_seguro(ctx, *args, **kwargs):
        try:
            return await ctx.send(*args, **kwargs)
        except (discord.NotFound, discord.Forbidden):
            return None

    class TermoSairView(discord.ui.View):
        def __init__(self, key, autor, partida_id):
            super().__init__(timeout=130)
            self.key   = key
            self.autor = autor
            self.partida_id = partida_id

        @discord.ui.button(label="Desistir", emoji=emoji("triste", "🚪"), style=discord.ButtonStyle.danger)
        async def desistir(self, interaction: discord.Interaction, button: discord.ui.Button):
            if interaction.user != self.autor:
                try:
                    await interaction.response.send_message("❌ Só quem iniciou pode desistir!", ephemeral=True)
                except (discord.NotFound, discord.Forbidden):
                    pass
                return
            estado = partidas_termo.get(self.key)
            if not estado or estado.get("partida_id") is not self.partida_id or not estado.get("ativa"):
                try:
                    await interaction.response.send_message("❌ Nenhuma partida ativa.", ephemeral=True)
                except (discord.NotFound, discord.Forbidden):
                    pass
                return
            palavra = estado["palavra"]
            estado["ativa"] = False
            partidas_termo.pop(self.key, None)
            self.stop()
            try:
                await interaction.response.send_message(
                    f"🏳️ {interaction.user.mention} desistiu! A palavra era **{palavra.upper()}**."
                )
            except (discord.NotFound, discord.Forbidden):
                pass

    @bot.command(name="termo")
    async def termo_cmd(ctx, tamanho: str = "5"):
        guild_id = str(ctx.guild.id)
        user_id  = str(ctx.author.id)
        key      = (guild_id, user_id)

        if key in partidas_termo:
            await enviar_seguro(ctx, "Você já tem uma partida em andamento! Termine ela antes.", delete_after=5)
            return

        tamanho_digitos = tamanho.strip()
        if not tamanho_digitos.isdigit():
            await enviar_seguro(
                ctx,
                f"`{tamanho}` não é um tamanho válido. Use um número entre 4 e 10 — ex: `r!termo 5`.",
                delete_after=6,
            )
            return

        tamanho = max(4, min(10, int(tamanho_digitos)))
        palavras = BANCO_PALAVRAS.get(str(tamanho), [])
        if not palavras:
            await enviar_seguro(ctx, f"Sem palavras de {tamanho} letras no banco.", delete_after=5)
            return

        palavra = random.choice(palavras)
        partida_id = object()
        view = None

        # Inicia estado da partida
        partidas_termo[key] = {
            "palavra":      palavra,
            "tamanho":      tamanho,
            "tentativas":   [],
            "tentativa_n":  0,
            "message":      None,
            "ativa":        True,
            "partida_id":   partida_id,
        }

        try:
            # Manda imagem inicial com botão de desistir
            buf     = gerar_frame([], 0, tamanho,
                                  mensagem=f"Adivinhe a palavra de {tamanho} letras! Digite no chat.")
            arquivo = discord.File(fp=buf, filename="termo.png")
            view    = TermoSairView(key, ctx.author, partida_id)
            msg     = await enviar_seguro(
                ctx,
                f"{emoji('gamer', '🟩')} **TERMO** — {tamanho} letras | {MAX_TENTATIVAS} tentativas\n"
                f"Digite sua primeira palavra, {ctx.author.mention}!",
                file=arquivo,
                view=view,
            )
            if msg is None:
                return
            partidas_termo[key]["message"] = msg

            # Loop de jogo
            def check(m):
                return (
                    m.author == ctx.author
                    and m.channel == ctx.channel
                    and partidas_termo.get(key, {}).get("partida_id") is partida_id
                    and partidas_termo.get(key, {}).get("ativa", False)
                )

            while partidas_termo.get(key, {}).get("ativa", False):
                estado = partidas_termo[key]

                try:
                    resposta = await bot.wait_for("message", check=check, timeout=120)
                except asyncio.TimeoutError:

                    estado_atual = partidas_termo.get(key)
                    if not estado_atual or estado_atual.get("partida_id") is not partida_id:
                        return

                    estado_atual["ativa"] = False
                    partidas_termo.pop(key, None)
                    await enviar_seguro(ctx, f"{ctx.author.mention} Tempo esgotado! A palavra era **{palavra.upper()}**.")
                    return

                chute = resposta.content.strip().lower()

                # Tenta deletar mensagem do jogador
                try:
                    await resposta.delete()
                except Exception:
                    pass

                # Valida tamanho
                if len(normalizar(chute)) != tamanho:
                    await enviar_seguro(
                        ctx,
                        f"A palavra deve ter **{tamanho} letras**!", delete_after=3
                    )
                    continue

                # Valida que é só letras
                if not chute.isalpha():
                    await enviar_seguro(ctx, "Use apenas letras!", delete_after=3)
                    continue

                # Avalia
                resultado = avaliar_tentativa(chute, palavra)
                estado["tentativas"].append(resultado)
                estado["tentativa_n"] += 1
                n_tentativa = estado["tentativa_n"]

                # Anima revelação
                animacao_ok = await animar_revelacao(
                    message         = estado["message"],
                    tentativas      = estado["tentativas"],
                    linha_revelada  = n_tentativa - 1,
                    n_letras        = tamanho,
                    tentativa_atual = n_tentativa,
                )
                if not animacao_ok:
                    estado["ativa"] = False
                    return

                # Verifica vitória
                if all(c["estado"] == "verde" for c in resultado):
                    estado["ativa"] = False

                    # Calcula recompensas com bônus
                    base_pontos = RECOMPENSAS[tamanho]["pontos"]
                    base_coins  = RECOMPENSAS[tamanho]["coins"]
                    mult        = BONUS_TENTATIVAS.get(n_tentativa, 1.0)
                    pontos_final = int(base_pontos * mult)
                    coins_final  = int(base_coins  * mult)

                    # Salva pontos no ranking
                    rows_r = await database.db_select("ranking", {"user_id": user_id, "id_servidor": guild_id})
                    atual  = rows_r[0]["pontos"] if rows_r else 0
                    await database.db_insert("ranking", {
                        "user_id": user_id, "id_servidor": guild_id,
                        "nome": ctx.author.display_name, "pontos": atual + pontos_final
                    }, upsert=True)
                    await atualizar_hall_da_fama(bot, ctx.guild)

                    await adicionar_coins(user_id, coins_final, ctx.author.display_name)

                    carteira = await get_ou_criar_carteira(user_id, ctx.author.display_name)
                    rows_c   = await database.db_select("carteira_global", {"user_id": user_id})
                    if rows_c:
                        atual_p = int(rows_c[0].get("partidas_jogadas") or 0)
                        await database.db_update("carteira_global",
                            {"user_id": user_id},
                            {"partidas_jogadas": atual_p + 1})

                    # Ranking global do Termo (/termo-ranking) — soma cross-server
                    rows_tg  = await database.db_select("termo_global", {"user_id": user_id})
                    atual_v  = int(rows_tg[0].get("vitorias") or 0)     if rows_tg else 0
                    atual_pt = int(rows_tg[0].get("pontos_termo") or 0) if rows_tg else 0
                    await database.db_insert("termo_global", {
                        "user_id": user_id,
                        "nome": ctx.author.display_name,
                        "vitorias": atual_v + 1,
                        "pontos_termo": atual_pt + pontos_final,
                    }, upsert=True)

                    # Mensagem de vitória
                    bonus_txt = f" (bônus {mult}x por acertar em {n_tentativa} tentativa{'s' if n_tentativa > 1 else ''}!)" if mult > 1 else ""
                    buf_final = gerar_frame(
                        estado["tentativas"], n_tentativa, tamanho,
                        mensagem=f"Parabéns! +{pontos_final} pts  +{coins_final} RC{bonus_txt}"
                    )
                    arquivo_final = discord.File(fp=buf_final, filename="termo.png")
                    try:
                        await estado["message"].edit(attachments=[arquivo_final])
                    except Exception:
                        pass

                    msg_vitoria = await enviar_seguro(
                        ctx,
                        f"{emoji('festa', '🎉')} {ctx.author.mention} acertou **{palavra.upper()}** em {n_tentativa} tentativa{'s' if n_tentativa > 1 else ''}!\n"
                        f"**+{pontos_final} pontos** | **+{coins_final} Roger Coins**{bonus_txt}"
                    )
                    if msg_vitoria:
                        await reagir(msg_vitoria, "fofo", fallback="🎉")
                    partidas_termo.pop(key, None)
                    return

                # Verifica derrota
                if n_tentativa >= MAX_TENTATIVAS:
                    estado["ativa"] = False

                    buf_final = gerar_frame(
                        estado["tentativas"], n_tentativa, tamanho,
                        mensagem=f"A palavra era: {palavra.upper()}"
                    )
                    arquivo_final = discord.File(fp=buf_final, filename="termo.png")
                    try:
                        await estado["message"].edit(attachments=[arquivo_final])
                    except Exception:
                        pass

                    msg_derrota = await enviar_seguro(
                        ctx,
                        f"{emoji('choraaao', '💀')} {ctx.author.mention} não acertou! A palavra era **{palavra.upper()}**."
                    )
                    if msg_derrota:
                        await reagir(msg_derrota, "choraaao", fallback="💀")
                    partidas_termo.pop(key, None)
                    return

                # Continua — atualiza imagem com estado atual
                buf_atual = gerar_frame(
                    estado["tentativas"], n_tentativa, tamanho,
                    mensagem=f"Tentativa {n_tentativa + 1}/{MAX_TENTATIVAS}"
                )
                arquivo_atual = discord.File(fp=buf_atual, filename="termo.png")
                try:
                    await estado["message"].edit(attachments=[arquivo_atual])
                except (discord.NotFound, discord.Forbidden):
                    estado["ativa"] = False
                    return
        finally:
            # Garante que a partida NUNCA fique travada caso algo dê
            # errado no meio do jogo (ex: erro transitório 503 do Discord) —
            # sem isso, o usuário ficava impedido de jogar de novo pra sempre.
            if view:
                view.stop()
            if partidas_termo.get(key, {}).get("partida_id") is partida_id:
                partidas_termo.pop(key, None)
