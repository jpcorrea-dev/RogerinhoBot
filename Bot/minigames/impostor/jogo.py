import discord
import asyncio
import random
from discord.ui import View, Button
from i18n import t
from config import banco
from minigames.impostor.canvas import gerar_imagem_vitoria_final
import database

# ── Views ─────────────────────────────────────────────────────────────────────

def criar_embed_lobby(jogadores):
    lista = "\n".join([f"• {j.display_name}" for j in jogadores]) if jogadores else "Ninguém entrou ainda..."
    embed = discord.Embed(title="🕵️ Jogo do Impostor",
                          description="Clique nos botões abaixo para entrar ou sair do lobby.",
                          color=0x5865F2)
    embed.add_field(name="👥 Jogadores", value=lista, inline=False)
    embed.add_field(name="📊 Status",    value=f"{len(jogadores)}/8 jogadores", inline=True)
    embed.add_field(name="⏳ Tempo",     value="30 segundos", inline=True)
    embed.set_footer(text="Mínimo: 3 jogadores • Máximo: 8")
    return embed


class LobbyView(View):
    def __init__(self, key, partidas):
        super().__init__(timeout=35)
        self.key      = key
        self.partidas = partidas

    @discord.ui.button(label="✅ Entrar", style=discord.ButtonStyle.green)
    async def entrar(self, interaction: discord.Interaction, button: Button):
        jogadores = self.partidas[self.key]["jogadores"]
        if interaction.user in jogadores:
            await interaction.response.send_message(t(str(interaction.guild_id),"ja_no_lobby"), ephemeral=True)
            return
        if len(jogadores) >= 8:
            await interaction.response.send_message(t(str(interaction.guild_id),"lobby_cheio"), ephemeral=True)
            return
        jogadores.append(interaction.user)
        await interaction.response.edit_message(embed=criar_embed_lobby(jogadores), view=self)

    @discord.ui.button(label="❌ Sair", style=discord.ButtonStyle.red)
    async def sair(self, interaction: discord.Interaction, button: Button):
        jogadores = self.partidas[self.key]["jogadores"]
        if interaction.user not in jogadores:
            await interaction.response.send_message(t(str(interaction.guild_id),"nao_no_lobby"), ephemeral=True)
            return
        jogadores.remove(interaction.user)
        await interaction.response.edit_message(embed=criar_embed_lobby(jogadores), view=self)


class VotoButton(discord.ui.Button):
    def __init__(self, jogador, emoji_cor):
        super().__init__(label=f"{jogador.display_name} (0)",
                         style=discord.ButtonStyle.secondary, emoji=emoji_cor)
        self.alvo_id     = str(jogador.id)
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
        ids_jogadores = [str(j.id) for j in self.jogadores]
        if str(interaction.user.id) not in ids_jogadores:
            await interaction.response.send_message(t(self.guild_id,"nao_na_partida"), ephemeral=True)
            return
        if str(interaction.user.id) == alvo_id:
            await interaction.response.send_message(t(self.guild_id,"auto_voto"), ephemeral=True)
            return
        ja_votou = interaction.user.id in self.votos
        self.votos[interaction.user.id] = alvo_id
        for child in self.children:
            if isinstance(child, VotoButton):
                total = list(self.votos.values()).count(child.alvo_id)
                child.label = f"{child.jogador_nome} ({total})"
        msg = t(self.guild_id,"voto_alterado") if ja_votou else t(self.guild_id,"voto_registrado")
        await interaction.response.send_message(msg, ephemeral=True)
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass


async def criar_menu_votacao(view, jogadores):
    cores = ["🔴","🔵","🟢","🟡","🟠","🟣","⚫","⚪"]
    for i, jogador in enumerate(jogadores):
        view.add_item(VotoButton(jogador, cores[i % len(cores)]))


# ── Lógica principal ──────────────────────────────────────────────────────────

async def iniciar_jogo(canal, jogadores, guild_id):
    categoria = random.choice(list(banco.keys()))
    palavra   = random.choice(banco[categoria])
    impostor  = random.choice(jogadores)

    # 1. DMs
    for jogador in jogadores:
        try:
            if jogador == impostor:
                embed_dm = discord.Embed(
                    title=t(guild_id,"dm_impostor_titulo"),
                    description=t(guild_id,"dm_impostor_desc").format(categoria=categoria),
                    color=0xFF0000)
            else:
                embed_dm = discord.Embed(
                    title=t(guild_id,"dm_inocente_titulo"),
                    description=t(guild_id,"dm_inocente_desc").format(palavra=palavra),
                    color=0x00FF00)
                embed_dm.set_footer(text=t(guild_id,"dm_inocente_rodape").format(categoria=categoria))
            await jogador.send(embed=embed_dm)
        except Exception:
            await canal.send(t(guild_id,"dm_erro").format(mencao=jogador.mention))

    # 2. Turnos em ordem aleatória
    ordem_fala = jogadores.copy()
    random.shuffle(ordem_fala)
    for jogador in ordem_fala:
        await canal.send(embed=discord.Embed(
            description=t(guild_id,"turno_jogador").format(mencao=jogador.mention),
            color=0xFFFF00))
        await asyncio.sleep(15)

    # 3. Votação
    view_votacao = VotacaoView(jogadores, impostor, guild_id)
    await criar_menu_votacao(view_votacao, jogadores)
    await canal.send(embed=discord.Embed(
        title=t(guild_id,"votacao_titulo"),
        description=t(guild_id,"votacao_desc"),
        color=0x2F3136), view=view_votacao)
    await asyncio.sleep(30)
    view_votacao.stop()

    # 4. Apuração
    if not view_votacao.votos:
        await canal.send(t(guild_id,"sem_votos").format(palavra=palavra))
        return

    contagem     = {}
    detalhes_votos = {}
    for autor_id, votado_id in view_votacao.votos.items():
        contagem[votado_id] = contagem.get(votado_id, 0) + 1
        autor_obj = next((m for m in jogadores if str(m.id) == str(autor_id)), None)
        if votado_id not in detalhes_votos: detalhes_votos[votado_id] = []
        if autor_obj: detalhes_votos[votado_id].append(autor_obj.mention)

    texto_resumo = ""
    for v_id, quem_votou in detalhes_votos.items():
        alvo = next((m for m in jogadores if str(m.id) == str(v_id)), None)
        if alvo: texto_resumo += f"👤 **{alvo.display_name}**: {', '.join(quem_votou)}\n"

    vencedor_voto_id = max(contagem, key=contagem.get)
    votos_max        = contagem[vencedor_voto_id]

    if list(contagem.values()).count(votos_max) > 1:
        await canal.send(embed=discord.Embed(
            title=t(guild_id,"palavra_era").format(palavra=palavra.upper()),
            description=f"**{t(guild_id,'empate_titulo')}**\n\n{texto_resumo}",
            color=0x808080))
        return

    vitoria_inocentes = int(vencedor_voto_id) == impostor.id
    cor_embed         = 0x00FF00 if vitoria_inocentes else 0xFF0000
    config            = await database.get_config(guild_id)
    idioma_atual      = config.get("idioma", "pt") if config else "pt"

    buffer = await gerar_imagem_vitoria_final(jogadores, impostor, vitoria_inocentes, idioma_atual)
    if buffer is None:
        resultado_txt = t(guild_id,"tripulantes_venceram") if vitoria_inocentes else t(guild_id,"impostor_escapou")
        await canal.send(
            f"**{t(guild_id,'palavra_era').format(palavra=palavra.upper())}**\n\n"
            f"{resultado_txt}\n\n"
            f"**{t(guild_id,'resumo_votacao_titulo')}**\n{texto_resumo or t(guild_id,'nenhum_voto')}")
        return

    embed_final = discord.Embed(title=t(guild_id,"palavra_era").format(palavra=palavra.upper()), color=cor_embed)
    embed_final.set_image(url="attachment://resultado.png")
    embed_final.add_field(name=t(guild_id,"resumo_votacao_titulo"),
                          value=texto_resumo or t(guild_id,"nenhum_voto"), inline=False)
    embed_final.set_footer(text=t(guild_id,"rodape_bot"))
    await canal.send(embed=embed_final, file=discord.File(fp=buffer, filename="resultado.png"))