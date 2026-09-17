import discord
import asyncio
from discord.ui import View, Button
from minigames.truco.canvas import gerar_mesa, gerar_imagem_mao, montar_stats_rodada
from minigames.truco.baralho import criar_baralho, forca_carta, carta_nome, VALORES
from rate_limiter import rate_limiter
from utils.visual import cores
from utils.emojis import emoji

PROXIMO_TRUCO = {
    "paulista": {1: 3, 3: 6, 6: 9, 9: 12},
    "mineiro":  {2: 4, 4: 6, 6: 10, 10: 12},
}

def proximo_truco(tipo, valor_atual):
    return PROXIMO_TRUCO[tipo].get(valor_atual, 12)

def valor_anterior_truco(tipo, valor_atual):
    inv = {v: k for k, v in PROXIMO_TRUCO[tipo].items()}
    return inv.get(valor_atual, valor_atual)

# ─────────────────────────────────────────────────────────────────────────────
# ESTADO
# ─────────────────────────────────────────────────────────────────────────────

class EstadoTruco:
    def __init__(self, jogadores, tipo, formato, guild_id, canal):
        self.jogadores   = jogadores
        self.tipo        = tipo
        self.formato     = formato
        self.guild_id    = guild_id
        self.canal       = canal
        self.bot         = canal._state._get_client()

        # Duplas: Cima(0)+Baixo(1) = Dupla 0 | Esq(2)+Dir(3) = Dupla 1
        if formato == "1x1":
            self.duplas = [[jogadores[0]], [jogadores[1]]]
        else:
            self.duplas = [[jogadores[0], jogadores[1]], [jogadores[2], jogadores[3]]]

        self.pontos           = [0, 0]
        self.rodada           = 0
        self.vez_idx          = 0
        self.deck             = []
        self.maos             = {}
        self.maos_iniciais    = {}
        self.vira             = None
        self.cartas_mesa      = {}
        self.truco_valor      = 1
        self.truco_pedido     = False
        self.truco_pedido_por = None
        self.ultimo_truco_por = None
        self.encerrado        = False
        self.correu           = False
        self.mensagem_mesa    = None
        self.historico_maos   = []

    def dupla_do(self, jogador):
        for i, d in enumerate(self.duplas):
            if jogador in d:
                return i
        return 0

    def jogador_da_vez(self):
        return self.jogadores[self.vez_idx]

    def avancar_vez(self, ignorar_mesa=True):
        total = len(self.jogadores)
        for _ in range(total):
            self.vez_idx = (self.vez_idx + 1) % total
            pid = str(self.jogadores[self.vez_idx].id)
            if not ignorar_mesa or pid not in self.cartas_mesa:
                return self.jogadores[self.vez_idx]
        return None

    def todos_jogaram(self):
        return len(self.cartas_mesa) == len(self.jogadores)

    def distribuir(self):
        self.deck             = criar_baralho()
        self.maos             = {}
        self.cartas_mesa      = {}
        self.historico_maos   = []
        self.correu           = False
        self.truco_pedido     = False
        self.ultimo_truco_por = None
        self.truco_valor      = 1 if self.tipo == 'paulista' else 2

        if self.tipo == "paulista":
            self.vira = self.deck.pop()
        else:
            self.vira = None

        for j in self.jogadores:
            self.maos[str(j.id)] = [self.deck.pop() for _ in range(3)]
        self.maos_iniciais = {pid: list(c) for pid, c in self.maos.items()}

    def calcular_vencedor_mao(self):
        melhor_f, melhor_d, empate = -1, None, False
        for pid, carta in self.cartas_mesa.items():
            f = forca_carta(carta, self.tipo, self.vira)
            d = self.dupla_do(next(j for j in self.jogadores if str(j.id) == pid))
            if f > melhor_f:
                melhor_f, melhor_d, empate = f, d, False
            elif f == melhor_f and melhor_d != d:
                empate = True
        return None if empate else melhor_d

    def _limite_especial(self):
        return 11 if self.tipo == "paulista" else 10

    def eh_mao_especial(self):
        lim = self._limite_especial()
        return max(self.pontos) == lim and min(self.pontos) < lim

    def eh_mao_de_ferro(self):
        lim = self._limite_especial()
        return self.pontos[0] == lim and self.pontos[1] == lim

    async def atualizar_mesa(self, stats=None):
        buf = await gerar_mesa(self, stats=stats)
        emb = discord.Embed(color=cores.SUCESSO).set_image(url="attachment://mesa.png")
        if self.mensagem_mesa is None:
            await rate_limiter.acquire()  # espaçamento global entre chamadas ao Discord
            self.mensagem_mesa = await self.canal.send(
                embed=emb, file=discord.File(fp=buf, filename="mesa.png")
            )
        else:
            try:
                await rate_limiter.acquire()
                await self.mensagem_mesa.edit(
                    embed=emb, attachments=[discord.File(fp=buf, filename="mesa.png")]
                )
            except Exception:
                await rate_limiter.acquire()
                self.mensagem_mesa = await self.canal.send(
                    embed=emb, file=discord.File(fp=buf, filename="mesa.png")
                )


# ─────────────────────────────────────────────────────────────────────────────
# LOBBY
# ─────────────────────────────────────────────────────────────────────────────

def criar_embed_lobby_truco(jogadores, tipo, formato):
    max_j = 2 if formato == "1x1" else 4
    lista = "\n".join(f"• {j.display_name}" for j in jogadores) or "Ninguém entrou ainda..."
    embed = discord.Embed(
        title="🃏 Truco — Lobby",
        description=f"**{'Paulista 🟡' if tipo == 'paulista' else 'Mineiro 🔵'}** | **{formato}**",
        color=cores.SUCESSO
    )
    embed.add_field(name="👥 Jogadores", value=lista, inline=False)
    embed.add_field(name="📊 Status", value=f"{len(jogadores)}/{max_j}", inline=True)
    embed.set_footer(text=f"Precisa de {max_j} jogadores para começar.")
    return embed


class LobbyTrucoView(View):
    def __init__(self, key, partidas, tipo, formato):
        super().__init__(timeout=65)
        self.key = key; self.partidas = partidas
        self.tipo = tipo; self.formato = formato

    @discord.ui.button(label="Entrar", emoji=emoji("joinha", "✅"), style=discord.ButtonStyle.green)
    async def entrar(self, interaction: discord.Interaction, button: Button):
        if self.key not in self.partidas:
            return await interaction.response.send_message("❌ Lobby expirou.", ephemeral=True)
        dados = self.partidas[self.key]
        jogadores = dados["jogadores"]
        max_j = 2 if self.formato == "1x1" else 4
        if interaction.user in jogadores:
            return await interaction.response.send_message("Você já está no lobby!", ephemeral=True)
        if len(jogadores) >= max_j:
            return await interaction.response.send_message("❌ Lobby cheio!", ephemeral=True)
        jogadores.append(interaction.user)
        if len(jogadores) >= max_j:
            self.partidas.pop(self.key, None)
            self.stop()
            emb = criar_embed_lobby_truco(jogadores, self.tipo, self.formato)
            emb.description = "✅ Lobby completo! Iniciando..."
            await interaction.response.edit_message(embed=emb, view=None)
            await iniciar_truco(interaction.channel, jogadores, self.tipo, self.formato,
                                str(interaction.guild_id))
            return
        await interaction.response.edit_message(
            embed=criar_embed_lobby_truco(jogadores, self.tipo, self.formato), view=self)

    @discord.ui.button(label="Sair", emoji=emoji("triste", "❌"), style=discord.ButtonStyle.red)
    async def sair(self, interaction: discord.Interaction, button: Button):
        if self.key not in self.partidas:
            return await interaction.response.send_message("❌ Lobby expirou.", ephemeral=True)
        jogadores = self.partidas[self.key]["jogadores"]
        if interaction.user not in jogadores:
            return await interaction.response.send_message("Você não está no lobby.", ephemeral=True)
        jogadores.remove(interaction.user)
        await interaction.response.edit_message(
            embed=criar_embed_lobby_truco(jogadores, self.tipo, self.formato), view=self)


# ─────────────────────────────────────────────────────────────────────────────
# VIEW JOGAR CARTA
# ─────────────────────────────────────────────────────────────────────────────

class JogarCartaView(View):
    def __init__(self, estado: EstadoTruco, jogador, msg_ref=None, pode_trucar=True):
        super().__init__(timeout=60)
        self.estado  = estado
        self.jogador = jogador
        self.msg_ref = msg_ref

        pid    = str(jogador.id)
        cartas = estado.maos.get(pid, [])
        iniciais = estado.maos_iniciais.get(pid, cartas)

        for carta in cartas:
            idx = iniciais.index(carta) + 1 if carta in iniciais else cartas.index(carta) + 1
            btn = Button(label=f"Carta {idx}", style=discord.ButtonStyle.primary, custom_id=f"c_{idx}")
            btn.callback = self._cb_carta(idx, carta)
            self.add_item(btn)

        dupla_jogador = estado.dupla_do(jogador)
        pode_aumentar = (estado.ultimo_truco_por is None) or (estado.ultimo_truco_por != dupla_jogador)

        if pode_trucar and not estado.truco_pedido and estado.truco_valor < 12 and pode_aumentar:
            lbl = {
                1:"Pedir Truco(3)", 3:"Pedir Seis(6)", 6:"Pedir Nove(9)", 9:"Pedir Doze(12)",
                2:"Pedir Truco(4)", 4:"Pedir Seis(6)", 10:"Pedir Doze(12)"
            }.get(estado.truco_valor)
            if lbl:
                btn_t = Button(label=f"🔥 {lbl}", style=discord.ButtonStyle.danger, custom_id="truco")
                btn_t.callback = self._cb_truco
                self.add_item(btn_t)

        btn_sair = Button(label="🚪 Sair da Mesa", style=discord.ButtonStyle.secondary, custom_id="sair_mesa")
        btn_sair.callback = self._cb_sair
        self.add_item(btn_sair)

    def _cb_carta(self, idx, carta):
        async def cb(interaction: discord.Interaction):
            if interaction.user != self.jogador:
                return await interaction.response.send_message("Não é sua vez!", ephemeral=True)
            pid = str(self.jogador.id)
            if carta not in self.estado.maos.get(pid, []):
                return await interaction.response.send_message("Carta inválida.", ephemeral=True)
            self.estado.maos[pid].remove(carta)
            self.estado.cartas_mesa[pid] = carta
            self.stop()
            await interaction.response.defer()
            if self.msg_ref:
                try: await self.msg_ref.delete()
                except: pass
        return cb

    async def _cb_truco(self, interaction: discord.Interaction):
        if interaction.user != self.jogador:
            return await interaction.response.send_message("Não é sua vez!", ephemeral=True)
        self.estado.truco_pedido     = True
        self.estado.truco_pedido_por = self.estado.dupla_do(self.jogador)
        self.stop()
        await interaction.response.defer()
        if self.msg_ref:
            try: await self.msg_ref.delete()
            except: pass

    async def _cb_sair(self, interaction: discord.Interaction):
        if interaction.user not in self.estado.jogadores:
            return await interaction.response.send_message("Você não está nesta partida.", ephemeral=True)
        nome = interaction.user.display_name
        self.estado.encerrado = True
        self.stop()
        await interaction.response.send_message(
            f"🚪 **{nome}** saiu da mesa. Partida encerrada!", ephemeral=False)
        if self.msg_ref:
            try: await self.msg_ref.delete()
            except: pass


# ─────────────────────────────────────────────────────────────────────────────
# VIEW TRUCO
# ─────────────────────────────────────────────────────────────────────────────

class TrucoView(View):
    def __init__(self, estado: EstadoTruco, dupla_responde_idx):
        super().__init__(timeout=45)
        self.estado          = estado
        self.dupla_idx       = dupla_responde_idx
        self.resposta        = None
        self.votos           = {}
        self.dupla           = estado.duplas[dupla_responde_idx]
        self.precisam_votar  = len(self.dupla)

        proximo = proximo_truco(estado.tipo, estado.truco_valor)
        correr_pts = estado.truco_valor

        btn_a = Button(label=f"✅ Aceitar ({proximo}pts)", style=discord.ButtonStyle.green)
        btn_a.callback = self._cb("aceitar")
        self.add_item(btn_a)

        btn_c = Button(label=f"🏃 Correr ({correr_pts}pt p/ eles)", style=discord.ButtonStyle.red)
        btn_c.callback = self._cb("correr")
        self.add_item(btn_c)

        if proximo < 12:
            proximo2 = proximo_truco(estado.tipo, proximo)
            btn_m = Button(label=f"🔺 Pedir {proximo2}", style=discord.ButtonStyle.blurple)
            btn_m.callback = self._cb("aumentar")
            self.add_item(btn_m)

    def _cb(self, acao):
        async def cb(interaction: discord.Interaction):
            if interaction.user not in self.dupla:
                return await interaction.response.send_message(
                    "Você não faz parte desta dupla!", ephemeral=True)

            uid = str(interaction.user.id)

            if acao == "correr":
                self.votos[uid] = "correr"
                votos_correr = sum(1 for v in self.votos.values() if v == "correr")
                if self.precisam_votar == 1 or votos_correr >= 2:
                    self.resposta = "correr"
                    self.stop()
                    return await interaction.response.send_message(
                        f"🏃 **{'Dupla correu' if votos_correr >= 2 else interaction.user.display_name + ' correu'}**!", delete_after=5)
                return await interaction.response.send_message(
                    f"🗳️ **{interaction.user.display_name}** votou **correr**. Aguardando parceiro...", delete_after=3)

            if self.precisam_votar == 1:
                self.votos = {uid: acao}
                self.resposta = acao
                self.stop()
                emoji = "✅" if acao == "aceitar" else "🔺"
                return await interaction.response.send_message(
                    f"{emoji} **{interaction.user.display_name}** {'aceitou' if acao == 'aceitar' else 'aumentou'}!", delete_after=5)

            self.votos[uid] = acao
            votos_acao = sum(1 for v in self.votos.values() if v == acao)

            if votos_acao >= 2:
                self.resposta = acao
                self.stop()
                emoji = "✅" if acao == "aceitar" else "🔺"
                return await interaction.response.send_message(
                    f"{emoji} Dupla **{'aceitou' if acao == 'aceitar' else 'aumentou'}**!", delete_after=5)

            await interaction.response.send_message(
                f"🗳️ **{interaction.user.display_name}** votou **{acao}**. Aguardando parceiro...", delete_after=3)
        return cb


# ─────────────────────────────────────────────────────────────────────────────
# VIEW MÃO DE 11/10
# ─────────────────────────────────────────────────────────────────────────────

class Mao11View(View):
    def __init__(self, estado: EstadoTruco, dupla_idx):
        super().__init__(timeout=60)
        self.estado    = estado
        self.dupla_idx = dupla_idx
        self.dupla     = estado.duplas[dupla_idx]
        self.votos     = {}
        self.decisao   = None  

        btn_j = Button(label="⚔️ Jogar", style=discord.ButtonStyle.green)
        btn_j.callback = self._cb("jogar")
        self.add_item(btn_j)

        pts_correr = 2 if estado.tipo == "mineiro" else 1
        btn_c = Button(label=f"🏃 Correr (Dá {pts_correr}pt p/ eles)", style=discord.ButtonStyle.red)
        btn_c.callback = self._cb("correr")
        self.add_item(btn_c)

    def _cb(self, acao):
        async def cb(interaction: discord.Interaction):
            if interaction.user not in self.dupla:
                return await interaction.response.send_message(
                    "Você não faz parte desta dupla!", ephemeral=True)
            uid = str(interaction.user.id)

            if acao == "correr":
                self.decisao = "correr"
                self.stop()
                return await interaction.response.send_message(
                    f"🏃 **{interaction.user.display_name}** decidiu correr!", delete_after=5)

            if len(self.dupla) == 1:
                self.decisao = "jogar"
                self.stop()
                return await interaction.response.send_message(
                    f"⚔️ **{interaction.user.display_name}** decidiu jogar!", delete_after=5)

            self.votos[uid] = acao
            if sum(1 for v in self.votos.values() if v == acao) >= 2:
                self.decisao = "jogar"
                self.stop()
                return await interaction.response.send_message(
                    "⚔️ Dupla decidiu jogar!", delete_after=5)
            await interaction.response.send_message(
                f"🗳️ **{interaction.user.display_name}** votou jogar. Aguardando parceiro...", delete_after=3)
        return cb


# ─────────────────────────────────────────────────────────────────────────────
# FLUXO PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

async def iniciar_truco(canal, jogadores, tipo, formato, guild_id):
    estado = EstadoTruco(jogadores, tipo, formato, guild_id, canal)

    while max(estado.pontos) < 12 and not estado.encerrado:
        await _jogar_rodada(estado)

    if max(estado.pontos) >= 12:
        await _anunciar_fim(estado)


async def _jogar_rodada(estado: EstadoTruco):
    estado.distribuir()
    estado.rodada += 1

    if estado.eh_mao_de_ferro():
        lim = estado._limite_especial()
        await estado.canal.send(
            f"⚔️ **MÃO DE FERRO!** Ambas as duplas com {lim}pts!\n"
            f"🚫 **NINGUÉM PODE VER SUAS PRÓPRIAS CARTAS.** Jogando às cegas — sem truco!", delete_after=10)
        await estado.atualizar_mesa()
        await _executar_vazas(estado, pode_trucar=False)
        return

    if estado.eh_mao_especial():
        lim         = estado._limite_especial()
        dupla_idx   = estado.pontos.index(lim)
        dupla       = estado.duplas[dupla_idx]
        nomes       = " & ".join(j.display_name for j in dupla)
        e_mineiro   = estado.tipo == "mineiro"
        val_jogar   = 4 if e_mineiro else 3
        pts_correr  = 2 if e_mineiro else 1
        nome_mao    = f"Mão de {'Dez' if e_mineiro else 'Onze'}"

        await _enviar_maos(estado)
        if e_mineiro and estado.formato == "2x2":
            await _enviar_maos_parceiro(estado, dupla_idx)

        view_m = Mao11View(estado, dupla_idx)
        info_extra = " (veja as cartas do seu parceiro na DM!)" if e_mineiro and estado.formato == "2x2" else ""
        msg_m = await estado.canal.send(
            f"🃏 **{nome_mao}!** A dupla **{nomes}** ({lim}pts) já viu suas cartas{info_extra}.\n"
            f"Jogam ou correm? (Jogar vale **{val_jogar}pts** | Correr = +{pts_correr}pt p/ adversários)",
            view=view_m
        )
        await view_m.wait()
        try: await msg_m.delete()
        except: pass

        if view_m.decisao == "correr":
            dupla_adv = 1 - dupla_idx
            estado.pontos[dupla_adv] += pts_correr
            nomes_adv = " & ".join(j.display_name for j in estado.duplas[dupla_adv])
            await estado.canal.send(
                f"🏃 **{nomes}** correu da {nome_mao}! +{pts_correr}pt para **{nomes_adv}**.", delete_after=5)
            
            try:
                stats = [("Correram da Mão Especial!", "aviso")]
                await estado.atualizar_mesa(stats=stats)
                await asyncio.sleep(3)
            except Exception:
                pass
            return

        estado.truco_valor = val_jogar
        await estado.atualizar_mesa()
        await _executar_vazas(estado, pode_trucar=False)
        return

    await _enviar_maos(estado)
    await estado.atualizar_mesa()
    await _executar_vazas(estado, pode_trucar=True)


async def _executar_vazas(estado: EstadoTruco, pode_trucar: bool):
    resultado_vazas = []   
    iniciou_vaza    = []   
    
    n = len(estado.jogadores)
    
    # Ordem fixa anti-horária: Baixo(1) -> Direita(3) -> Cima(0) -> Esquerda(2)
    sequencia_ah = [1, 0] if n == 2 else [1, 3, 0, 2]
    
    # Quem corta o baralho / começa a rodada. Rotaciona baseado na rodada.
    idx_seq = (estado.rodada - 1) % n
    proximo_inicio = sequencia_ah[idx_seq]

    for vaza_num in range(3):
        estado.cartas_mesa = {}
        estado.vez_idx     = proximo_inicio
        iniciou_vaza.append(proximo_inicio)

        vencedor_dupla = await _jogar_vaza(estado, pode_trucar)

        if estado.encerrado or estado.correu:
            return

        resultado_vazas.append(vencedor_dupla)
        dupla_ganha = _avaliar_vazas(resultado_vazas)

        # Lógica: Quem ganha a vaza é o próximo a jogar
        if vencedor_dupla is not None:
            ultima_mao = estado.historico_maos[-1]
            pid_forte = ultima_mao["carta_forte"][0]
            # Busca o índice exato do jogador que bateu a maior carta
            for i, j in enumerate(estado.jogadores):
                if str(j.id) == pid_forte:
                    proximo_inicio = i
                    break
        else:
            # Cangou (empate): quem iniciou esta vaza, inicia a próxima
            proximo_inicio = iniciou_vaza[-1] 

        if dupla_ganha == "continua":
            continue
        elif dupla_ganha == "ninguem":
            await estado.canal.send("⚖️ Empate nas três vazas! Ninguém pontua.", delete_after=5)
            return
        else:
            estado.pontos[dupla_ganha] += estado.truco_valor
            stats = montar_stats_rodada(estado, estado.historico_maos)
            await estado.atualizar_mesa(stats=stats)
            await asyncio.sleep(4)
            if estado.pontos[dupla_ganha] >= 12:
                estado.encerrado = True
            return


def _avaliar_vazas(resultados):
    n = len(resultados)
    if n == 1:
        return "continua"
    if n == 2:
        m1, m2 = resultados
        if m1 is not None and m2 is not None:
            if m1 == m2: return m1   
            return "continua"  
        if m1 is None and m2 is not None: return m2   
        if m1 is not None and m2 is None: return m1   
        return "continua"

    m1, m2, m3 = resultados
    if m1 is None and m2 is None and m3 is None:
        return "ninguem"
    votos = [0, 0]
    for r in resultados:
        if r is not None: votos[r] += 1
    if votos[0] > votos[1]: return 0
    if votos[1] > votos[0]: return 1
    if m1 is not None: return m1
    return "ninguem"


async def _jogar_vaza(estado: EstadoTruco, pode_trucar: bool):
    n = len(estado.jogadores)
    inicio = estado.vez_idx
    
    sequencia_ah = [1, 0] if n == 2 else [1, 3, 0, 2]
    
    idx_inicio = sequencia_ah.index(inicio) if inicio in sequencia_ah else 0
    ordem = sequencia_ah[idx_inicio:] + sequencia_ah[:idx_inicio]

    for i in ordem:
        estado.vez_idx = i
        jogador = estado.jogador_da_vez()
        pid     = str(jogador.id)

        view = JogarCartaView(estado, jogador, msg_ref=None, pode_trucar=pode_trucar)
        await rate_limiter.acquire()
        msg_vez = await estado.canal.send(f"🎴 **{jogador.mention}**, é sua vez!", view=view)
        view.msg_ref = msg_vez
        await view.wait()

        try:
            await rate_limiter.acquire()
            await msg_vez.delete()
        except: pass

        if estado.encerrado:
            return None

        if estado.truco_pedido:
            await _resolver_truco(estado)
            if estado.encerrado or estado.correu:
                return None
            
            view2 = JogarCartaView(estado, jogador, msg_ref=None, pode_trucar=False)
            await rate_limiter.acquire()
            msg_vez2 = await estado.canal.send(f"🎴 **{jogador.mention}**, jogue sua carta!", view=view2)
            view2.msg_ref = msg_vez2
            await view2.wait()
            
            try:
                await rate_limiter.acquire()
                await msg_vez2.delete()
            except: pass
            
            if estado.encerrado or estado.correu:
                return None

        if pid not in estado.cartas_mesa:
            if estado.maos.get(pid):
                carta_auto = estado.maos[pid].pop(0)
                estado.cartas_mesa[pid] = carta_auto
                await estado.canal.send(
                    f"⏱️ **{jogador.display_name}** demorou — jogou automaticamente.", delete_after=4)

        await estado.atualizar_mesa()

    vencedor = estado.calcular_vencedor_mao()

    if estado.cartas_mesa:
        pid_forte = max(estado.cartas_mesa.items(),
                        key=lambda x: forca_carta(x[1], estado.tipo, estado.vira))[0]
        estado.historico_maos.append({
            "carta_forte": (pid_forte, estado.cartas_mesa[pid_forte]),
            "vencedor": vencedor
        })
        stats_p = montar_stats_rodada(estado, estado.historico_maos, parcial=True)
        await estado.atualizar_mesa(stats=stats_p)

    return vencedor


async def _resolver_truco(estado: EstadoTruco):
    msg_ant = None

    while True:
        dupla_pediu    = estado.truco_pedido_por
        dupla_responde = 1 - dupla_pediu
        nomes_pediu    = " & ".join(j.display_name for j in estado.duplas[dupla_pediu])
        nomes_responde = " & ".join(j.display_name for j in estado.duplas[dupla_responde])
        proximo        = proximo_truco(estado.tipo, estado.truco_valor)

        view = TrucoView(estado, dupla_responde)
        nova = await estado.canal.send(
            f"🔥 **{nomes_pediu}** pediu! Valerá **{proximo}pts**.\n"
            f"**{nomes_responde}**, o que fazem?",
            view=view
        )
        if msg_ant:
            try: await msg_ant.delete()
            except: pass
        msg_ant = nova

        await view.wait()

        async def _limpar():
            if msg_ant:
                try: await msg_ant.delete()
                except: pass

        if view.resposta == "correr":
            pts = valor_anterior_truco(estado.tipo, proximo_truco(estado.tipo, estado.truco_valor))
            estado.pontos[dupla_pediu] += pts
            estado.truco_pedido = False
            estado.correu = True
            await _limpar()
            
            try:
                stats = [("Correram do Truco!", "aviso")]
                await estado.atualizar_mesa(stats=stats)
                await asyncio.sleep(3)
            except Exception:
                pass

            if max(estado.pontos) >= 12:
                estado.encerrado = True
            return

        if view.resposta == "aceitar":
            estado.truco_valor  = proximo
            estado.truco_pedido = False
            estado.ultimo_truco_por = dupla_pediu
            await _limpar()
            return

        if view.resposta == "aumentar":
            estado.truco_valor      = proximo
            estado.truco_pedido_por = dupla_responde

        if view.resposta is None:
            estado.pontos[dupla_pediu] += estado.truco_valor
            estado.truco_pedido = False
            estado.correu = True
            await _limpar()
            
            try:
                stats = [("Tempo expirado no Truco!", "aviso")]
                await estado.atualizar_mesa(stats=stats)
                await asyncio.sleep(3)
            except Exception:
                pass

            if max(estado.pontos) >= 12:
                estado.encerrado = True
            return


async def _enviar_maos_parceiro(estado: EstadoTruco, dupla_idx: int):
    dupla = estado.duplas[dupla_idx]
    if len(dupla) < 2:
        return
    j0, j1 = dupla[0], dupla[1]
    for remetente, destinatario in [(j0, j1), (j1, j0)]:
        pid = str(remetente.id)
        mao = estado.maos.get(pid, [])
        try:
            buf = gerar_imagem_mao(mao)
            await destinatario.send(
                content=f"🔍 **Cartas do seu parceiro {remetente.display_name} — Mão de Dez:**",
                file=discord.File(fp=buf, filename="parceiro.png")
            )
        except Exception:
            pass

async def _enviar_maos(estado: EstadoTruco):
    for jogador in estado.jogadores:
        pid = str(jogador.id)
        mao = estado.maos.get(pid, [])
        try:
            buf = gerar_imagem_mao(mao)
            vira = f"\n🔄 Vira: **{carta_nome(estado.vira)}**" if estado.tipo == "paulista" and estado.vira else ""
            await jogador.send(
                content=f"**Suas cartas — Rodada {estado.rodada}**{vira}",
                file=discord.File(fp=buf, filename="mao.png")
            )
        except Exception:
            await estado.canal.send(
                f"⚠️ Não consegui enviar cartas para {jogador.mention}. Ative as DMs!", delete_after=5)


async def _anunciar_fim(estado: EstadoTruco):
    idx   = 0 if estado.pontos[0] >= estado.pontos[1] else 1
    nomes = " & ".join(j.display_name for j in estado.duplas[idx])
    embed = discord.Embed(
        title="🏆 Fim de Jogo!",
        description=f"**{nomes}** venceu!\n\nPlacar: **{estado.pontos[0]}** x **{estado.pontos[1]}**",
        color=cores.PREMIUM
    )
    await estado.canal.send(embed=embed)