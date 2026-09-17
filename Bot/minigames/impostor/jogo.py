import discord
import asyncio
import random
from discord.ui import View, Button
from i18n import t
from config import banco
from minigames.impostor.canvas import gerar_imagem_vitoria_final
from rate_limiter import rate_limiter
import database
from utils.visual import cores
from utils.emojis import emoji

# ── Embed do Lobby ────────────────────────────────────────────────────────────
def criar_embed_lobby(jogadores):
    lista = "\n".join([f"• {j.display_name}" for j in jogadores]) if jogadores else "Ninguém entrou ainda..."
    embed = discord.Embed(
        title="🕵️ Jogo do Impostor",
        description="Clique nos botões abaixo para entrar ou sair do lobby.",
        color=cores.INFO
    )
    embed.add_field(name="👥 Jogadores", value=lista, inline=False)
    embed.add_field(name="📊 Status",    value=f"{len(jogadores)}/8 jogadores", inline=True)
    embed.add_field(name="⏳ Tempo",     value="30 segundos", inline=True)
    embed.set_footer(text="Mínimo: 3 jogadores • Máximo: 8")
    return embed


# ── Views do Lobby ────────────────────────────────────────────────────────────
class LobbyView(View):
    def __init__(self, key, partidas):
        super().__init__(timeout=35)
        self.key      = key
        self.partidas = partidas

    @discord.ui.button(label="Entrar", emoji=emoji("joinha", "✅"), style=discord.ButtonStyle.green)
    async def entrar(self, interaction: discord.Interaction, button: Button):
        # Verifica se a partida ainda existe (bot pode ter reiniciado)
        if self.key not in self.partidas:
            await interaction.response.send_message(
                "❌ Este lobby expirou. Use `/iniciar` para criar um novo.", ephemeral=True
            )
            return
        jogadores = self.partidas[self.key]["jogadores"]
        if interaction.user in jogadores:
            msg = await t(str(interaction.guild_id), "ja_no_lobby")
            await interaction.response.send_message(msg, ephemeral=True)
            return
        if len(jogadores) >= 8:
            msg = await t(str(interaction.guild_id), "lobby_cheio")
            await interaction.response.send_message(msg, ephemeral=True)
            return
        jogadores.append(interaction.user)
        await interaction.response.edit_message(embed=criar_embed_lobby(jogadores), view=self)

    @discord.ui.button(label="Sair", emoji=emoji("triste", "❌"), style=discord.ButtonStyle.red)
    async def sair(self, interaction: discord.Interaction, button: Button):
        if self.key not in self.partidas:
            await interaction.response.send_message(
                "❌ Este lobby expirou.", ephemeral=True
            )
            return
        jogadores = self.partidas[self.key]["jogadores"]
        if interaction.user not in jogadores:
            msg = await t(str(interaction.guild_id), "nao_no_lobby")
            await interaction.response.send_message(msg, ephemeral=True)
            return
        jogadores.remove(interaction.user)
        await interaction.response.edit_message(embed=criar_embed_lobby(jogadores), view=self)


# ── Botões de Votação ─────────────────────────────────────────────────────────
class VotoButton(discord.ui.Button):
    def __init__(self, jogador, emoji_cor):
        super().__init__(
            label=f"{jogador.display_name} (0)",
            style=discord.ButtonStyle.secondary,
            emoji=emoji_cor
        )
        self.alvo_id      = str(jogador.id)
        self.jogador_nome = jogador.display_name

    async def callback(self, interaction: discord.Interaction):
        await self.view.processar_voto(interaction, self.alvo_id)


class VotacaoView(discord.ui.View):
    def __init__(self, jogadores, impostor, guild_id):
        super().__init__(timeout=30)
        self.jogadores = jogadores
        self.impostor  = impostor
        self.guild_id  = guild_id
        self.votos     = {}

    async def processar_voto(self, interaction: discord.Interaction, alvo_id: str):

        await interaction.response.defer(ephemeral=True)

        ids_jogadores = [str(j.id) for j in self.jogadores]
        if str(interaction.user.id) not in ids_jogadores:
            msg = await t(self.guild_id, "nao_na_partida")
            await interaction.followup.send(msg, ephemeral=True)
            return
        if str(interaction.user.id) == alvo_id:
            msg = await t(self.guild_id, "auto_voto")
            await interaction.followup.send(msg, ephemeral=True)
            return

        ja_votou = interaction.user.id in self.votos
        self.votos[interaction.user.id] = alvo_id

        # Atualiza contagem nos botões
        for child in self.children:
            if isinstance(child, VotoButton):
                total = list(self.votos.values()).count(child.alvo_id)
                child.label = f"{child.jogador_nome} ({total})"

        msg = await t(self.guild_id, "voto_alterado" if ja_votou else "voto_registrado")
        await interaction.followup.send(msg, ephemeral=True)
        try:
            await rate_limiter.acquire()
            await interaction.message.edit(view=self)
        except Exception:
            pass


async def criar_menu_votacao(view, jogadores):
    cores = ["🔴", "🔵", "🟢", "🟡", "🟠", "🟣", "⚫", "⚪"]
    for i, jogador in enumerate(jogadores):
        view.add_item(VotoButton(jogador, cores[i % len(cores)]))


# ── Lógica Principal do Jogo ──────────────────────────────────────────────────
async def iniciar_jogo(canal, jogadores, guild_id):
    """Executa o jogo completo: DMs → turnos → votação → resultado."""
    categoria = random.choice(list(banco.keys()))
    palavra   = random.choice(banco[categoria])
    impostor  = random.choice(jogadores)

    # 1. Envia DMs para todos
    for jogador in jogadores:
        try:
            if jogador == impostor:
                embed_dm = discord.Embed(
                    title=await t(guild_id, "dm_impostor_titulo"),
                    description=(await t(guild_id, "dm_impostor_desc")).format(categoria=categoria),
                    color=cores.ERRO
                )
            else:
                embed_dm = discord.Embed(
                    title=await t(guild_id, "dm_inocente_titulo"),
                    description=(await t(guild_id, "dm_inocente_desc")).format(palavra=palavra),
                    color=cores.SUCESSO
                )
                embed_dm.set_footer(text=(await t(guild_id, "dm_inocente_rodape")).format(categoria=categoria))
            await jogador.send(embed=embed_dm)
        except Exception:
            await canal.send((await t(guild_id, "dm_erro")).format(mencao=jogador.mention))

    # 2. Turnos de fala em ordem aleatória
    ordem_fala = jogadores.copy()
    random.shuffle(ordem_fala)
    for jogador in ordem_fala:
        await canal.send(embed=discord.Embed(
            description=(await t(guild_id, "turno_jogador")).format(mencao=jogador.mention),
            color=cores.AVISO
        ))
        await asyncio.sleep(15)

    # 3. Votação — filtra jogadores que saíram do servidor durante o jogo
    jogadores_validos = []
    for j in jogadores:
        try:
            membro = canal.guild.get_member(j.id)
            if membro is not None:
                jogadores_validos.append(j)
        except Exception:
            pass

    # Se o impostor saiu, avisa e encerra (vitória dos inocentes)
    if impostor not in jogadores_validos:
        await canal.send(embed=discord.Embed(
            title="🕵️ O Impostor fugiu!",
            description=f"**{impostor.display_name}** saiu do servidor durante a partida.\n🏆 **Vitória dos Tripulantes!**\n\n🔍 A palavra era: **{palavra.upper()}**",
            color=cores.SUCESSO
        ))
        return

    # Se ficaram menos de 3 jogadores válidos, não dá pra votar
    if len(jogadores_validos) < 3:
        await canal.send(embed=discord.Embed(
            description="❌ Jogadores insuficientes para a votação. Partida encerrada.",
            color=cores.ERRO
        ))
        return

    view_votacao = VotacaoView(jogadores_validos, impostor, guild_id)
    await criar_menu_votacao(view_votacao, jogadores_validos)
    await canal.send(
        embed=discord.Embed(
            title=await t(guild_id, "votacao_titulo"),
            description=await t(guild_id, "votacao_desc"),
            color=cores.PRIMARIA
        ),
        view=view_votacao
    )
    await asyncio.sleep(30)
    view_votacao.stop()

    # 4. Apuração dos votos
    if not view_votacao.votos:
        await canal.send((await t(guild_id, "sem_votos")).format(palavra=palavra))
        return

    contagem       = {}
    detalhes_votos = {}
    for autor_id, votado_id in view_votacao.votos.items():
        contagem[votado_id] = contagem.get(votado_id, 0) + 1
        autor_obj = next((m for m in jogadores_validos if str(m.id) == str(autor_id)), None)
        if votado_id not in detalhes_votos:
            detalhes_votos[votado_id] = []
        if autor_obj:
            detalhes_votos[votado_id].append(autor_obj.mention)

    texto_resumo = ""
    for v_id, quem_votou in detalhes_votos.items():
        alvo = next((m for m in jogadores_validos if str(m.id) == str(v_id)), None)
        if alvo:
            texto_resumo += f"👤 **{alvo.display_name}**: {', '.join(quem_votou)}\n"

    vencedor_voto_id = max(contagem, key=contagem.get)
    votos_max        = contagem[vencedor_voto_id]

    # Empate = vitória do Impostor (votação dividida, ele escapou)
    if list(contagem.values()).count(votos_max) > 1:
        config_emp    = await database.get_config(guild_id)
        idioma_emp    = config_emp.get("idioma", "pt") if config_emp else "pt"
        buffer_emp    = await gerar_imagem_vitoria_final(jogadores_validos, impostor, False, idioma_emp)

        embed_empate = discord.Embed(
            title=(await t(guild_id, "palavra_era")).format(palavra=palavra.upper()),
            description=(
                f"⚖️ **Empate na votação — o Impostor escapou!**\n\n"
                f"🕵️ O impostor era: **{impostor.display_name}**\n\n"
                f"{texto_resumo}"
            ),
            color=cores.ERRO
        )
        if buffer_emp:
            embed_empate.set_image(url="attachment://resultado.png")
            await canal.send(embed=embed_empate, file=discord.File(fp=buffer_emp, filename="resultado.png"))
        else:
            await canal.send(embed=embed_empate)
        return

    vitoria_inocentes = int(vencedor_voto_id) == impostor.id
    cor_embed         = cores.SUCESSO if vitoria_inocentes else cores.ERRO
    config            = await database.get_config(guild_id)
    idioma_atual      = config.get("idioma", "pt") if config else "pt"

    buffer = await gerar_imagem_vitoria_final(jogadores_validos, impostor, vitoria_inocentes, idioma_atual)

    # Sem imagem: envia texto simples
    if buffer is None:
        resultado_txt = (
            await t(guild_id, "tripulantes_venceram")
            if vitoria_inocentes
            else await t(guild_id, "impostor_escapou")
        )
        await canal.send(
            f"**{(await t(guild_id, 'palavra_era')).format(palavra=palavra.upper())}**\n\n"
            f"{resultado_txt}\n\n"
            f"**{await t(guild_id, 'resumo_votacao_titulo')}**\n"
            f"{texto_resumo or await t(guild_id, 'nenhum_voto')}"
        )
        return

    embed_final = discord.Embed(
        title=(await t(guild_id, "palavra_era")).format(palavra=palavra.upper()),
        color=cor_embed
    )
    embed_final.set_image(url="attachment://resultado.png")
    embed_final.add_field(
        name=await t(guild_id, "resumo_votacao_titulo"),
        value=texto_resumo or await t(guild_id, "nenhum_voto"),
        inline=False
    )
    embed_final.set_footer(text=await t(guild_id, "rodape_bot"))
    await canal.send(embed=embed_final, file=discord.File(fp=buffer, filename="resultado.png"))