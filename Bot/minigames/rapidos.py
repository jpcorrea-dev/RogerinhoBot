import asyncio
import random

from discord.ext import commands

import discord
from economia.moedas import adicionar_coins
from minigames.rapidos_canvas import gerar_forca, gerar_painel

PALAVRAS_FORCA = [
    "discord", "pipoca", "abacaxi", "aventura", "chocolate",
    "servidor", "amizade", "diversao", "mochila", "computador",
]
ESCOLHAS_PPT = {"pedra": "pedra", "p": "pedra", "rock": "pedra", "r": "pedra",
                "papel": "papel", "pa": "papel", "paper": "papel",
                "tesoura": "tesoura", "t": "tesoura", "scissors": "tesoura", "s": "tesoura"}
VITORIAS_PPT = {("pedra", "tesoura"), ("papel", "pedra"), ("tesoura", "papel")}


async def _premiar(ctx, quantidade):
    await adicionar_coins(str(ctx.author.id), quantidade, ctx.author.display_name)


def _arquivo(buf, nome):
    return discord.File(fp=buf, filename=nome)


def registrar(bot):
    partidas_forca = {}
    partidas_numero = {}

    class ForcaView(discord.ui.View):
        def __init__(self, ctx, palavra, mensagem):
            super().__init__(timeout=130)
            self.ctx = ctx
            self.palavra = palavra
            self.letras = set(palavra)
            self.descobertas = set()
            self.erros = set()
            self.letras_usadas = set()
            self.mensagem = mensagem
            self.finalizada = False
            self._montar_botoes()

        def _montar_botoes(self):
            self.clear_items()
            for codigo in range(ord("a"), ord("z") + 1):
                letra = chr(codigo)
                botao = discord.ui.Button(
                    label=letra.upper(), style=discord.ButtonStyle.secondary,
                    row=(codigo - ord("a")) // 9,
                    disabled=self.finalizada or letra in self.letras_usadas,
                    custom_id=f"forca_{letra}"
                )
                if letra in self.letras_usadas:
                    botao.style = discord.ButtonStyle.success if letra in self.letras else discord.ButtonStyle.danger
                botao.callback = self._escolher(letra)
                self.add_item(botao)

            sair = discord.ui.Button(label="Desistir", style=discord.ButtonStyle.danger, row=3,
                                     disabled=self.finalizada, custom_id="forca_sair")
            sair.callback = self._sair
            self.add_item(sair)

        async def on_timeout(self):
            if self.finalizada:
                return
            self.finalizada = True
            self.stop()
            await self._atualizar(f"Tempo esgotado. A palavra era **{self.palavra.upper()}**.")

        def _pode_jogar(self, interaction):
            return interaction.user.id == self.ctx.author.id and not self.finalizada

        async def _atualizar(self, texto=None):
            self._montar_botoes()
            arquivo = _arquivo(
                gerar_forca(self.palavra, self.descobertas, self.erros, self.letras_usadas),
                "forca.png"
            )
            await self.mensagem.edit(content=texto or "Escolha uma letra para continuar.", attachments=[arquivo], view=self)

        def _escolher(self, letra):
            async def callback(interaction):
                if not self._pode_jogar(interaction):
                    await interaction.response.send_message("Esta partida não é sua ou já terminou.", ephemeral=True)
                    return
                self.letras_usadas.add(letra)
                if letra in self.letras:
                    self.descobertas.add(letra)
                    texto = "Boa! A letra está na palavra."
                else:
                    self.erros.add(letra)
                    texto = "Essa letra não aparece na palavra."
                venceu = self.descobertas == self.letras
                perdeu = len(self.erros) >= 6
                if venceu or perdeu:
                    self.finalizada = True
                    self.stop()
                    if venceu:
                        await _premiar(self.ctx, 15)
                        texto = f"Você venceu e ganhou **15 Roger Coins**. Palavra: **{self.palavra.upper()}**."
                    else:
                        texto = f"A forca caiu. A palavra era **{self.palavra.upper()}**."
                    await interaction.response.defer()
                    await self._atualizar(texto)
                    return
                await interaction.response.defer()
                await self._atualizar(texto)
            return callback

        async def _sair(self, interaction):
            if not self._pode_jogar(interaction):
                await interaction.response.send_message("Esta partida não é sua ou já terminou.", ephemeral=True)
                return
            self.finalizada = True
            self.stop()
            await interaction.response.defer()
            await self._atualizar(f"Partida encerrada. A palavra era **{self.palavra.upper()}**.")

    @bot.command(name="forca")
    async def forca(ctx):
        if ctx.guild is None:
            await ctx.send("Esse jogo só funciona dentro de um servidor.")
            return
        chave = (ctx.guild.id, ctx.author.id)
        if chave in partidas_forca:
            await ctx.send("Você já tem uma partida de Forca em andamento.", delete_after=5)
            return
        partidas_forca[chave] = True
        palavra = random.choice(PALAVRAS_FORCA)
        arquivo = _arquivo(gerar_forca(palavra, set(), set(), set()), "forca.png")
        mensagem = await ctx.send("Escolha uma letra para começar.", file=arquivo)
        view = ForcaView(ctx, palavra, mensagem)
        await mensagem.edit(view=view)
        try:
            await view.wait()
        finally:
            partidas_forca.pop(chave, None)

    @bot.command(name="numero", aliases=["adivinhe"])
    async def adivinhe_numero(ctx):
        if ctx.guild is None:
            await ctx.send("Esse jogo só funciona dentro de um servidor.")
            return
        chave = (ctx.guild.id, ctx.author.id)
        if chave in partidas_numero:
            await ctx.send("Você já tem uma partida de Adivinhe o Número em andamento.", delete_after=5)
            return
        partidas_numero[chave] = True
        numero = random.randint(1, 100)
        tentativas = 0
        try:
            arquivo = _arquivo(gerar_painel("ADIVINHE O NUMERO", [
                "Escolha um palpite entre 1 e 100.",
                "Tentativas restantes: 7",
            ]), "numero.png")
            painel = await ctx.send(file=arquivo)
            while tentativas < 7:
                arquivo = _arquivo(gerar_painel("ADIVINHE O NUMERO", [
                    "Escolha um palpite entre 1 e 100.",
                    f"Tentativas restantes: {7 - tentativas}",
                ]), "numero.png")
                await painel.edit(attachments=[arquivo])

                def check(mensagem_recebida):
                    return mensagem_recebida.author == ctx.author and mensagem_recebida.channel == ctx.channel

                try:
                    resposta = await bot.wait_for("message", check=check, timeout=90)
                except asyncio.TimeoutError:
                    await ctx.send(f"Tempo esgotado. O número era **{numero}**.")
                    return
                if not resposta.content.strip().isdigit() or not 1 <= int(resposta.content.strip()) <= 100:
                    await ctx.send("Envie um número entre 1 e 100.", delete_after=4)
                    continue
                tentativas += 1
                palpite = int(resposta.content.strip())
                if palpite == numero:
                    premio = max(5, 25 - (tentativas - 1) * 3)
                    await _premiar(ctx, premio)
                    await ctx.send(f"Acertou em {tentativas} tentativa(s) e ganhou **{premio} Roger Coins**.")
                    return
                await ctx.send(f"O número é **{'maior' if palpite < numero else 'menor'}** que {palpite}.", delete_after=5)
            await ctx.send(f"Suas tentativas acabaram. O número era **{numero}**.")
        finally:
            partidas_numero.pop(chave, None)

    @bot.command(name="ppt", aliases=["pedrapapeltesoura"])
    async def pedra_papel_tesoura(ctx, escolha=None):
        escolha = ESCOLHAS_PPT.get((escolha or "").lower())
        if escolha is None:
            await ctx.send("Use `r!ppt pedra`, `r!ppt papel` ou `r!ppt tesoura`.")
            return
        bot_escolha = random.choice(("pedra", "papel", "tesoura"))
        resultado = "EMPATE" if escolha == bot_escolha else "VITORIA" if (escolha, bot_escolha) in VITORIAS_PPT else "DERROTA"
        if resultado == "VITORIA":
            await _premiar(ctx, 8)
        arquivo = _arquivo(gerar_painel("PEDRA, PAPEL E TESOURA", [
            f"Você: {escolha.upper()}", f"Rogerinho: {bot_escolha.upper()}",
            f"{resultado}  |  {'+8 Roger Coins' if resultado == 'VITORIA' else 'sem recompensa'}",
        ], discord.Color.green().to_rgb()), "ppt.png")
        await ctx.send(file=arquivo)

    @bot.command(name="dados")
    async def dados(ctx, faces: str = "6"):
        try:
            lados = max(2, min(100, int(faces)))
        except ValueError:
            lados = 6
        resultado = random.randint(1, lados)
        arquivo = _arquivo(gerar_painel("ROLAGEM DE DADOS", [f"Dado: D{lados}", f"Resultado: {resultado}"], (100, 180, 240)), "dados.png")
        await ctx.send(file=arquivo)

    @bot.command(name="roleta")
    async def roleta(ctx):
        numero = random.randint(0, 36)
        cor = "verde" if numero == 0 else random.choice(("vermelho", "preto"))
        arquivo = _arquivo(gerar_painel("ROLETA", [f"Número: {numero}", f"Cor: {cor.upper()}"], (220, 92, 92) if cor == "vermelho" else (220, 220, 220)), "roleta.png")
        await ctx.send(file=arquivo)

    @bot.command(name="moeda", aliases=["caracoroa"])
    async def cara_ou_coroa(ctx, palpite=None):
        resultado = random.choice(("cara", "coroa"))
        palpite = {"heads": "cara", "tails": "coroa"}.get((palpite or "").lower(), (palpite or "").lower())
        linhas = [f"Resultado: {resultado.upper()}"]
        if palpite in ("cara", "coroa"):
            acertou = palpite == resultado
            if acertou:
                await _premiar(ctx, 5)
            linhas.append("Você acertou  |  +5 Roger Coins" if acertou else "Você não acertou desta vez")
        else:
            linhas.append("Use r!moeda cara ou r!moeda coroa para apostar")
        arquivo = _arquivo(gerar_painel("CARA OU COROA", linhas, (220, 190, 90)), "moeda.png")
        await ctx.send(file=arquivo)
from economia.moedas import adicionar_coins


PALAVRAS_FORCA = [
    "discord", "pipoca", "abacaxi", "aventura", "chocolate",
    "servidor", "amizade", "diversao", "mochila", "computador",
]

ESCOLHAS_PPT = {
    "pedra": "pedra",
    "p": "pedra",
    "rock": "pedra",
    "r": "pedra",
    "papel": "papel",
    "pa": "papel",
    "paper": "papel",
    "tesoura": "tesoura",
    "t": "tesoura",
    "scissors": "tesoura",
    "s": "tesoura",
}

VITORIAS_PPT = {
    ("pedra", "tesoura"),
    ("papel", "pedra"),
    ("tesoura", "papel"),
}


def _guild_only(ctx):
    return ctx.guild is not None


async def _premiar(ctx, quantidade: int):
    await adicionar_coins(str(ctx.author.id), quantidade, ctx.author.display_name)


def registrar(bot):
    partidas_forca = {}
    partidas_numero = {}

    @bot.command(name="forca")
    async def forca(ctx):
        if not _guild_only(ctx):
            await ctx.send("Esse jogo só funciona dentro de um servidor.")
            return

        chave = (ctx.guild.id, ctx.author.id)
        if chave in partidas_forca:
            await ctx.send("Você já tem uma partida de Forca em andamento.", delete_after=5)
            return

        palavra = random.choice(PALAVRAS_FORCA)
        letras = set(palavra)
        descobertas = set()
        erros = set()
        partidas_forca[chave] = True

        def mostrar():
            return " ".join(letra if letra in descobertas else "_" for letra in palavra)

        await ctx.send(
            f"Forca iniciada: **{mostrar()}**\n"
            "Envie uma letra ou tente a palavra inteira. Você tem 6 erros."
        )

        def check(mensagem):
            return (
                mensagem.author == ctx.author
                and mensagem.channel == ctx.channel
                and chave in partidas_forca
            )

        erros_maximos = 6
        try:
            while len(erros) < erros_maximos and descobertas != letras:
                try:
                    resposta = await bot.wait_for("message", check=check, timeout=120)
                except asyncio.TimeoutError:
                    await ctx.send(f"Tempo esgotado. A palavra era **{palavra}**.")
                    return

                tentativa = resposta.content.strip().lower()
                if len(tentativa) == 1 and tentativa.isalpha():
                    if tentativa in letras:
                        descobertas.add(tentativa)
                        texto = f"Acertou: **{mostrar()}**"
                    else:
                        erros.add(tentativa)
                        texto = f"Letra errada. Erros: {len(erros)}/{erros_maximos}"
                elif tentativa == palavra:
                    descobertas = letras.copy()
                    texto = f"Você encontrou a palavra: **{palavra}**"
                else:
                    await ctx.send("Envie uma única letra ou a palavra inteira.", delete_after=4)
                    continue

                await ctx.send(f"{texto}\nErros usados: {', '.join(sorted(erros)) or 'nenhum'}")

            if descobertas == letras:
                await _premiar(ctx, 15)
                await ctx.send("Você venceu a Forca e ganhou **15 Roger Coins**.")
            else:
                await ctx.send(f"Fim de jogo. A palavra era **{palavra}**.")
        finally:
            partidas_forca.pop(chave, None)

    @bot.command(name="numero", aliases=["adivinhe"])
    async def adivinhe_numero(ctx):
        if not _guild_only(ctx):
            await ctx.send("Esse jogo só funciona dentro de um servidor.")
            return

        chave = (ctx.guild.id, ctx.author.id)
        if chave in partidas_numero:
            await ctx.send("Você já tem uma partida de Adivinhe o Número em andamento.", delete_after=5)
            return

        numero = random.randint(1, 100)
        tentativas = 0
        partidas_numero[chave] = True
        await ctx.send("Pensei em um número de **1 a 100**. Você tem 7 tentativas.")

        def check(mensagem):
            return (
                mensagem.author == ctx.author
                and mensagem.channel == ctx.channel
                and chave in partidas_numero
            )

        try:
            while tentativas < 7:
                try:
                    resposta = await bot.wait_for("message", check=check, timeout=90)
                except asyncio.TimeoutError:
                    await ctx.send(f"Tempo esgotado. O número era **{numero}**.")
                    return

                if not resposta.content.strip().isdigit():
                    await ctx.send("Envie um número entre 1 e 100.", delete_after=4)
                    continue

                palpite = int(resposta.content.strip())
                if not 1 <= palpite <= 100:
                    await ctx.send("O número precisa estar entre 1 e 100.", delete_after=4)
                    continue

                tentativas += 1
                if palpite == numero:
                    premio = max(5, 25 - (tentativas - 1) * 3)
                    await _premiar(ctx, premio)
                    await ctx.send(f"Acertou em {tentativas} tentativa(s) e ganhou **{premio} Roger Coins**.")
                    return

                dica = "maior" if palpite < numero else "menor"
                await ctx.send(f"O número é **{dica}** que {palpite}. Tentativa {tentativas}/7.")

            await ctx.send(f"Suas tentativas acabaram. O número era **{numero}**.")
        finally:
            partidas_numero.pop(chave, None)

    @bot.command(name="ppt", aliases=["pedrapapeltesoura"])
    async def pedra_papel_tesoura(ctx, escolha: str = None):
        escolha = ESCOLHAS_PPT.get((escolha or "").lower())
        if escolha is None:
            await ctx.send("Use `r!ppt pedra`, `r!ppt papel` ou `r!ppt tesoura`.")
            return

        bot_escolha = random.choice(("pedra", "papel", "tesoura"))
        if escolha == bot_escolha:
            await ctx.send(f"Empate. Nós dois escolhemos **{escolha}**.")
        elif (escolha, bot_escolha) in VITORIAS_PPT:
            await _premiar(ctx, 8)
            await ctx.send(f"Você venceu: **{escolha}** ganha de **{bot_escolha}**. +8 Roger Coins.")
        else:
            await ctx.send(f"Você perdeu: **{bot_escolha}** ganha de **{escolha}**.")

    @bot.command(name="dados")
    async def dados(ctx, faces: str = "6"):
        try:
            lados = int(faces)
        except ValueError:
            lados = 6
        lados = max(2, min(100, lados))
        resultado = random.randint(1, lados)
        await ctx.send(f"Resultado do dado de {lados} faces: **{resultado}**.")

    @bot.command(name="roleta")
    async def roleta(ctx):
        numero = random.randint(0, 36)
        cor = "verde" if numero == 0 else random.choice(("vermelho", "preto"))
        await ctx.send(f"A roleta parou no **{numero} {cor}**.")

    @bot.command(name="moeda", aliases=["caracoroa"])
    async def cara_ou_coroa(ctx, palpite: str = None):
        resultado = random.choice(("cara", "coroa"))
        palpite = {"heads": "cara", "tails": "coroa"}.get(
            (palpite or "").lower(), (palpite or "").lower()
        )
        if palpite not in ("cara", "coroa"):
            await ctx.send(f"A moeda deu **{resultado}**. Use `r!moeda cara` ou `r!moeda coroa` para apostar.")
            return
        if palpite == resultado:
            await _premiar(ctx, 5)
            await ctx.send(f"Deu **{resultado}**. Você acertou e ganhou **5 Roger Coins**.")
        else:
            await ctx.send(f"Deu **{resultado}**. Dessa vez não foi.")