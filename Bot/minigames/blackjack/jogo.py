"""
jogo.py — Blackjack do Rogerinho
Comando: /blackjack aposta:<valor>
Botões:  Pedir | Parar | Dobrar (só na 1ª jogada) | Sair
"""

import io
import random
import discord
from discord import app_commands
from discord.ext import commands
import database
from economia.moedas import get_ou_criar_carteira, adicionar_coins
from minigames.blackjack.canvas import gerar_mesa
from utils.emojis import reagir, emoji

# ── Baralho Blackjack ─────────────────────────────────────────────────────────
# Usa as cartas do truco + 8, 9, 10 se existirem; se não, 8/9/10 têm valor normal
NAIPES  = ["paus", "copas", "espadas", "ouros"]
VALORES = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

VALOR_CARTA = {
    "A": 11, "2": 2, "3": 3, "4": 4, "5": 5,
    "6": 6,  "7": 7, "8": 8, "9": 9, "10": 10,
    "J": 10, "Q": 10, "K": 10,
}

# Partidas ativas: {user_id: EstadoPartida}
partidas_ativas: dict = {}


def criar_baralho():
    deck = [(v, n) for n in NAIPES for v in VALORES]
    random.shuffle(deck)
    return deck


def calcular_total(mao: list) -> int:
    total = 0
    ases  = 0
    for val, _ in mao:
        pts = VALOR_CARTA.get(val, 10)
        total += pts
        if val == "A":
            ases += 1
    while total > 21 and ases:
        total -= 10
        ases  -= 1
    return total


class EstadoPartida:
    def __init__(self, user_id, guild_id, aposta, coins, nome, avatar_bytes):
        self.user_id      = user_id
        self.guild_id     = guild_id
        self.aposta       = aposta
        self.coins        = coins       # saldo no início da rodada
        self.nome         = nome
        self.avatar_bytes = avatar_bytes
        self.deck         = criar_baralho()
        self.mao_jogador  = [self._puxar(), self._puxar()]
        self.mao_dealer   = [self._puxar(), self._puxar()]
        self.primeira_jogada = True     # para double down
        self.encerrada    = False
        self.dobrou       = False

    def _puxar(self):
        if not self.deck:
            self.deck = criar_baralho()
        return self.deck.pop()

    @property
    def total_jogador(self):
        return calcular_total(self.mao_jogador)

    @property
    def total_dealer(self):
        return calcular_total(self.mao_dealer)

    def pedir(self):
        self.mao_jogador.append(self._puxar())
        self.primeira_jogada = False

    def dobrar(self):
        self.mao_jogador.append(self._puxar())
        self.aposta      *= 2
        self.dobrou       = True
        self.primeira_jogada = False

    def jogar_dealer(self):
        """Dealer saca até 17+."""
        while self.total_dealer < 17:
            self.mao_dealer.append(self._puxar())

    def resultado(self) -> str:
        tj = self.total_jogador
        td = self.total_dealer
        if tj > 21:
            return "bust"
        if tj == 21 and len(self.mao_jogador) == 2:
            return "blackjack"
        if td > 21 or tj > td:
            return "vitoria"
        if tj == td:
            return "empate"
        return "derrota"

    def ganho(self, resultado: str) -> int:
        """Retorna o valor TOTAL a creditar (já inclui devolução da aposta quando aplicável)."""
        if resultado == "blackjack":
            return self.aposta + int(self.aposta * 1.5)  # aposta + 150%
        if resultado == "vitoria":
            return self.aposta * 2                        # aposta de volta + lucro
        if resultado == "empate":
            return self.aposta                            # só devolve a aposta
        return 0                                          # derrota: já foi descontada


# ── View de botões Principal (Mesa do Jogo) ───────────────────────────────────

class BlackjackView(discord.ui.View):
    def __init__(self, partida: EstadoPartida):
        super().__init__(timeout=120)
        self.partida = partida
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        self.clear_items()
        p = self.partida

        btn_pedir = discord.ui.Button(
            label="Pedir",
            emoji="🃏",
            style=discord.ButtonStyle.primary,
            custom_id="bj_pedir",
            disabled=p.encerrada,
        )
        btn_pedir.callback = self.pedir
        self.add_item(btn_pedir)

        btn_parar = discord.ui.Button(
            label="Parar",
            emoji="✋",
            style=discord.ButtonStyle.secondary,
            custom_id="bj_parar",
            disabled=p.encerrada,
        )
        btn_parar.callback = self.parar
        self.add_item(btn_parar)

        # Double down: só na primeira jogada e se tiver saldo
        pode_dobrar = (
            p.primeira_jogada
            and not p.encerrada
            and p.coins >= p.aposta * 2
        )
        btn_dobrar = discord.ui.Button(
            label="Dobrar",
            emoji="⚡",
            style=discord.ButtonStyle.success,
            custom_id="bj_dobrar",
            disabled=not pode_dobrar,
        )
        btn_dobrar.callback = self.dobrar
        self.add_item(btn_dobrar)

        btn_sair = discord.ui.Button(
            label="Sair da Mesa",
            emoji=emoji("triste", "🚪"),
            style=discord.ButtonStyle.danger,
            custom_id="bj_sair",
        )
        btn_sair.callback = self.sair
        self.add_item(btn_sair)

    async def _checar_dono(self, interaction: discord.Interaction) -> bool:
        if str(interaction.user.id) != self.partida.user_id:
            await interaction.response.send_message(
                "❌ Esta mesa não é sua!", ephemeral=True
            )
            return False
        return True

    async def _renderizar(self, interaction: discord.Interaction,
                           mostrar_dealer=False, resultado=None):
        # Defer imediato para evitar timeout de 3s do Discord
        await interaction.response.defer()

        p   = self.partida
        buf = await gerar_mesa(
            jogador_nome    = p.nome,
            jogador_avatar  = p.avatar_bytes,
            mao_jogador     = p.mao_jogador,
            mao_dealer      = p.mao_dealer,
            total_jogador   = p.total_jogador,
            total_dealer    = p.total_dealer,
            aposta          = p.aposta,
            coins_jogador   = p.coins,
            mostrar_dealer  = mostrar_dealer,
            resultado       = resultado,
        )
        file = discord.File(fp=buf, filename="blackjack.png")
        self._atualizar_botoes()
        await interaction.edit_original_response(
            content      = "",
            attachments  = [file],
            view         = self if not p.encerrada else None,
        )

    async def _encerrar(self, interaction: discord.Interaction):
        p   = self.partida
        p.jogar_dealer()
        res   = p.resultado()
        ganho = p.ganho(res)   # valor total a creditar (0 em derrota)
        p.encerrada = True

        # p.coins = saldo após descontar aposta; ganho já inclui devolução
        novo_saldo = p.coins + ganho
        await database.db_update(
            "carteira_global",
            {"user_id": p.user_id},
            {"coins": max(0, novo_saldo)},
        )
        p.coins = max(0, novo_saldo)

        partidas_ativas.pop(p.user_id, None)
        await self._renderizar(interaction, mostrar_dealer=True, resultado=res)

        # Botão jogar novamente numa nova mensagem
        view_novo = JogarNovamenteView(p)
        msg_novo = await interaction.followup.send(
            f"{'🎉' if res in ('vitoria','blackjack') else '💸'} "
            f"Quer jogar novamente com a mesma aposta de **{p.aposta:,}** 🪙?".replace(",", "."),
            view=view_novo,
            ephemeral=False,
            wait=True # Garante que o objeto da mensagem seja retornado e salvo
        )
        view_novo.message = msg_novo # Salva a referência para o timeout apagar depois

        if res in ("vitoria", "blackjack"):
            await reagir(msg_novo, "sorrisao", fallback="🎉")
        elif res == "derrota":
            await reagir(msg_novo, "triste", fallback="💸")
        else:  # empate
            await reagir(msg_novo, "confirmado", fallback="🤝")

        self.stop()

    # Botões e Callbacks da Mesa principal
    async def pedir(self, interaction: discord.Interaction):
        if not await self._checar_dono(interaction): return
        p = self.partida
        p.pedir()
        if p.total_jogador >= 21:
            await self._encerrar(interaction)
        else:
            await self._renderizar(interaction)

    async def parar(self, interaction: discord.Interaction):
        if not await self._checar_dono(interaction): return
        await self._encerrar(interaction)

    async def dobrar(self, interaction: discord.Interaction):
        if not await self._checar_dono(interaction): return
        p = self.partida
        p.dobrar()
        # Cobra a aposta extra imediatamente
        saldo_atual = p.coins
        await database.db_update(
            "carteira_global",
            {"user_id": p.user_id},
            {"coins": max(0, saldo_atual - p.aposta // 2)},
        )
        await self._encerrar(interaction)

    async def sair(self, interaction: discord.Interaction):
        if not await self._checar_dono(interaction): return
        await interaction.response.defer()
        p = self.partida
        p.encerrada = True
        partidas_ativas.pop(p.user_id, None)
        await interaction.edit_original_response(
            content     = "👋 Você saiu da mesa. Até a próxima!",
            attachments = [],
            view        = None,
        )
        self.stop()

    async def on_timeout(self):
        p = self.partida
        if not p.encerrada:
            p.encerrada = True
            partidas_ativas.pop(p.user_id, None)


# ── View do Botão Fim de Jogo (Jogar Novamente) ────────────────────────────────

class JogarNovamenteView(discord.ui.View):
    def __init__(self, partida_anterior: "EstadoPartida"):
        super().__init__(timeout=30) # ⏳ Tempo reduzido para 30 segundos
        self.p = partida_anterior
        self.message = None

    @discord.ui.button(label="Jogar Novamente", emoji=emoji("festa", "🔄"), style=discord.ButtonStyle.success)
    async def jogar_novamente(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.p.user_id:
            await interaction.response.send_message("❌ Este botão não é seu!", ephemeral=True)
            return
        if self.p.user_id in partidas_ativas:
            await interaction.response.send_message("⚠️ Você já tem uma mesa aberta!", ephemeral=True)
            return

        aposta = self.p.aposta
        carteira = await get_ou_criar_carteira(self.p.user_id, self.p.nome)
        coins    = int(carteira.get("coins", 0))

        if coins < aposta:
            await interaction.response.send_message(
                f"❌ Saldo insuficiente! Você tem **{coins:,}** 🪙 mas a aposta é **{aposta:,}** 🪙.".replace(",", "."),
                ephemeral=True,
            )
            self.stop()
            return

        await interaction.response.defer()
        
        try:
            await interaction.message.delete()
        except Exception:
            pass
            
        self.stop()

        # Desconta aposta e cria nova partida
        await database.db_update("carteira_global", {"user_id": self.p.user_id}, {"coins": coins - aposta})

        nova = EstadoPartida(
            user_id      = self.p.user_id,
            guild_id     = self.p.guild_id,
            aposta       = aposta,
            coins        = coins - aposta,
            nome         = self.p.nome,
            avatar_bytes = self.p.avatar_bytes,
        )
        partidas_ativas[self.p.user_id] = nova

        buf = await gerar_mesa(
            jogador_nome   = nova.nome,
            jogador_avatar = nova.avatar_bytes,
            mao_jogador    = nova.mao_jogador,
            mao_dealer     = nova.mao_dealer,
            total_jogador  = nova.total_jogador,
            total_dealer   = nova.total_dealer,
            aposta         = nova.aposta,
            coins_jogador  = nova.coins,
            mostrar_dealer = False,
            resultado      = None,
        )
        view = BlackjackView(nova)
        await interaction.followup.send(
            file=discord.File(fp=buf, filename="blackjack.png"),
            view=view,
        )

    @discord.ui.button(label="Sair da Mesa", emoji=emoji("triste", "🚪"), style=discord.ButtonStyle.secondary)
    async def sair(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.p.user_id:
            await interaction.response.send_message("❌ Este botão não é seu!", ephemeral=True)
            return
            
        await interaction.response.defer()
        
        # 🗑️ Tenta deletar a mensagem com os botões ao sair da mesa
        try:
            await interaction.message.delete()
        except Exception:
            pass
            
        self.stop()

    async def on_timeout(self):
    
        if self.message:
            try:
                await self.message.delete()
            except Exception:
                pass


# ── Comando ───────────────────────────────────────────────────────────────────

def registrar(bot):

    @bot.tree.command(
        name        = "blackjack",
        description = "🃏 Jogue Blackjack contra o dealer Rogerinho!"
    )
    @app_commands.guild_only()
    @app_commands.describe(aposta="Quantidade de Roger Coins para apostar")
    async def blackjack(interaction: discord.Interaction, aposta: int):
        user_id  = str(interaction.user.id)
        guild_id = str(interaction.guild_id)
        nome     = interaction.user.display_name

        # Validações
        if aposta <= 0:
            await interaction.response.send_message(
                "❌ A aposta deve ser maior que zero.", ephemeral=True
            )
            return

        if user_id in partidas_ativas:
            await interaction.response.send_message(
                "⚠️ Você já tem uma mesa aberta! Termine a partida atual primeiro.",
                ephemeral=True,
            )
            return

        # Verifica saldo
        carteira = await get_ou_criar_carteira(user_id, nome)
        coins    = int(carteira.get("coins", 0))

        if coins < aposta:
            await interaction.response.send_message(
                f"❌ Você não tem coins suficientes!\n"
                f"Saldo: **{coins:,}** 🪙 | Aposta: **{aposta:,}** 🪙".replace(",", "."),
                ephemeral=True,
            )
            return

        # Defer antes das operações lentas (avatar + canvas)
        await interaction.response.defer()

        # Desconta a aposta imediatamente
        await database.db_update(
            "carteira_global",
            {"user_id": user_id},
            {"coins": coins - aposta},
        )
        saldo_apos_aposta = coins - aposta

        # Busca avatar
        av_url = interaction.user.display_avatar.replace(size=128, format="png").url
        import aiohttp
        av_bytes = b""
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(av_url) as r:
                    if r.status == 200:
                        av_bytes = await r.read()
        except Exception:
            pass

        # Cria partida
        partida = EstadoPartida(
            user_id      = user_id,
            guild_id     = guild_id,
            aposta       = aposta,
            coins        = saldo_apos_aposta,
            nome         = nome,
            avatar_bytes = av_bytes,
        )
        partidas_ativas[user_id] = partida

        # Blackjack imediato?
        if partida.total_jogador == 21:
            partida.jogar_dealer()
            res   = partida.resultado()
            ganho = partida.ganho(res)
            novo  = saldo_apos_aposta + ganho
            await database.db_update(
                "carteira_global",
                {"user_id": user_id},
                {"coins": max(0, novo)},
            )
            partida.coins = max(0, novo)
            partida.encerrada = True
            partidas_ativas.pop(user_id, None)

            buf = await gerar_mesa(
                jogador_nome   = nome,
                jogador_avatar = av_bytes,
                mao_jogador    = partida.mao_jogador,
                mao_dealer     = partida.mao_dealer,
                total_jogador  = partida.total_jogador,
                total_dealer   = partida.total_dealer,
                aposta         = aposta,
                coins_jogador  = partida.coins,
                mostrar_dealer = True,
                resultado      = res,
            )
            
            view_novo = JogarNovamenteView(partida)
            msg_novo = await interaction.followup.send(
                content = f"🎉 Blackjack! Quer jogar novamente com a mesma aposta de **{aposta:,}** 🪙?".replace(",", "."),
                file=discord.File(fp=buf, filename="blackjack.png"),
                view=view_novo,
                wait=True
            )
            view_novo.message = msg_novo
            return

        # Jogo normal
        buf = await gerar_mesa(
            jogador_nome   = nome,
            jogador_avatar = av_bytes,
            mao_jogador    = partida.mao_jogador,
            mao_dealer     = partida.mao_dealer,
            total_jogador  = partida.total_jogador,
            total_dealer   = partida.total_dealer,
            aposta         = aposta,
            coins_jogador  = saldo_apos_aposta,
            mostrar_dealer = False,
            resultado      = None,
        )
        view = BlackjackView(partida)
        await interaction.followup.send(
            file=discord.File(fp=buf, filename="blackjack.png"),
            view=view,
        )