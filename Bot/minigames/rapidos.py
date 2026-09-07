import asyncio
import random
import re

import discord
from discord.ext import commands

from economia.moedas import adicionar_coins
from minigames.rapidos_canvas import gerar_forca, gerar_roleta
from utils.emojis import emoji

PALAVRAS_FORCA = [
    "discord", "pipoca", "abacaxi", "aventura", "chocolate",
    "servidor", "amizade", "diversao", "mochila", "computador",
]
ESCOLHAS_PPT = {
    "pedra": "pedra", "p": "pedra", "rock": "pedra", "r": "pedra",
    "papel": "papel", "pa": "papel", "paper": "papel",
    "tesoura": "tesoura", "t": "tesoura", "scissors": "tesoura", "s": "tesoura",
}
VITORIAS_PPT = {("pedra", "tesoura"), ("papel", "pedra"), ("tesoura", "papel")}


async def _premiar(ctx, quantidade):
    await adicionar_coins(str(ctx.author.id), quantidade, ctx.author.display_name)


def _arquivo(buf, nome):
    return discord.File(fp=buf, filename=nome)


def registrar(bot):
    partidas_forca = {}
    partidas_numero = {}

    async def rolagem_de_dados(message):
        if message.author.bot:
            return
        prefixo = bot.command_prefix if isinstance(bot.command_prefix, str) else "r!"
        encontrado = re.fullmatch(
            rf"{re.escape(prefixo)}(\d+)d(\d+)", message.content.strip().lower()
        )
        if not encontrado:
            return
        quantidade = int(encontrado.group(1))
        lados = int(encontrado.group(2))
        if not 1 <= quantidade <= 20 or not 2 <= lados <= 1000:
            await message.channel.send(
                f"{emoji('confuso', '⚠️')} Use entre 1 e 20 dados, com 2 a 1000 lados. Ex.: `r!2d20`."
            )
            return
        resultados = [random.randint(1, lados) for _ in range(quantidade)]
        lista = "  ".join(f"[{resultado}]" for resultado in resultados)
        await message.channel.send(
            f"{emoji('gamer', '🎲')} **{quantidade}d{lados}**\n"
            f"Resultados: {lista}\nTotal: **{sum(resultados)}**"
        )

    bot.add_listener(rolagem_de_dados, "on_message")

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
            for indice, letras in enumerate(("abcdefghijklm", "nopqrstuvwxyz")):
                opcoes = [
                    discord.SelectOption(
                        label=letra.upper(), value=letra,
                        description="Escolher esta letra"
                    )
                    for letra in letras if letra not in self.letras_usadas
                ]
                menu = discord.ui.Select(
                    placeholder=f"Escolha uma letra ({'A-M' if indice == 0 else 'N-Z'})",
                    options=opcoes or [discord.SelectOption(label="Todas usadas", value="_")],
                    row=indice,
                    disabled=self.finalizada or not opcoes,
                    custom_id=f"forca_menu_{indice}",
                )
                menu.callback = self._escolher_menu(menu)
                self.add_item(menu)
            sair = discord.ui.Button(
                label="Desistir", style=discord.ButtonStyle.danger, row=2,
                disabled=self.finalizada, custom_id="forca_sair"
            )
            sair.callback = self._sair
            self.add_item(sair)

        async def on_timeout(self):
            if not self.finalizada:
                self.finalizada = True
                self.stop()
                await self._atualizar(f"Tempo esgotado. A palavra era **{self.palavra.upper()}**.")

        def _pode_jogar(self, interaction):
            return interaction.user.id == self.ctx.author.id and not self.finalizada

        async def _atualizar(self, texto=None):
            self._montar_botoes()
            arquivo = _arquivo(gerar_forca(
                self.palavra, self.descobertas, self.erros, self.letras_usadas
            ), "forca.png")
            await self.mensagem.edit(
                content=texto or "Escolha uma letra no teclado abaixo.",
                attachments=[arquivo], view=self
            )

        def _escolher_menu(self, menu):
            async def callback(interaction):
                if not self._pode_jogar(interaction):
                    await interaction.response.send_message(
                        "Esta partida não é sua ou já terminou.", ephemeral=True
                    )
                    return
                await self._processar_letra(interaction, menu.values[0])
            return callback

        async def _processar_letra(self, interaction, letra):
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

        async def _sair(self, interaction):
            if not self._pode_jogar(interaction):
                await interaction.response.send_message(
                    "Esta partida não é sua ou já terminou.", ephemeral=True
                )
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
        mensagem = await ctx.send(
            "Escolha uma letra no teclado abaixo.",
            file=_arquivo(gerar_forca(palavra, set(), set(), set()), "forca.png")
        )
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
            painel = await ctx.send(
                f"{emoji('pensando', '🔢')} Pensei em um número de **1 a 100**. Você tem 7 tentativas."
            )
            while tentativas < 7:
                await painel.edit(content=(
                    f"{emoji('pensando', '🔢')} Escolha um número entre **1 e 100**. "
                    f"Tentativas restantes: **{7 - tentativas}**."
                ))
                def check(mensagem_recebida):
                    return mensagem_recebida.author == ctx.author and mensagem_recebida.channel == ctx.channel
                try:
                    resposta = await bot.wait_for("message", check=check, timeout=90)
                except asyncio.TimeoutError:
                    await ctx.send(f"{emoji('bocejando', '⏰')} Tempo esgotado. O número era **{numero}**.")
                    return
                if not resposta.content.strip().isdigit() or not 1 <= int(resposta.content.strip()) <= 100:
                    await ctx.send("Envie um número entre 1 e 100.", delete_after=4)
                    continue
                tentativas += 1
                palpite = int(resposta.content.strip())
                if palpite == numero:
                    premio = max(5, 25 - (tentativas - 1) * 3)
                    await _premiar(ctx, premio)
                    await ctx.send(f"{emoji('festa', '🎉')} Acertou em {tentativas} tentativa(s) e ganhou **{premio} Roger Coins**.")
                    return
                await ctx.send(f"{emoji('pensando', '💡')} O número é **{'maior' if palpite < numero else 'menor'}** que {palpite}.", delete_after=5)
            await ctx.send(f"{emoji('triste', '😔')} Suas tentativas acabaram. O número era **{numero}**.")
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
            await ctx.send(f"{emoji('feliz', '🎉')} Você venceu! **{escolha}** ganha de **{bot_escolha}**. +8 Roger Coins.")
        elif resultado == "EMPATE":
            await ctx.send(f"{emoji('confuso', '🤝')} Empate: os dois escolheram **{escolha}**.")
        else:
            await ctx.send(f"{emoji('triste', '😔')} Você perdeu. **{bot_escolha}** ganha de **{escolha}**.")

    @bot.command(name="roleta")
    async def roleta(ctx, aposta=None):
        apostas = {
            "vermelho": "vermelho", "red": "vermelho",
            "preto": "preto", "black": "preto",
            "verde": "verde", "green": "verde",
        }
        cor_aposta = apostas.get((aposta or "").lower())
        if cor_aposta is None:
            await ctx.send(
                f"{emoji('pensando', '🎰')} Escolha uma cor: `r!roleta vermelho`, "
                "`r!roleta preto` ou `r!roleta verde`."
            )
            return

        cor = random.choices(
            ("vermelho", "preto", "verde"), weights=(18, 18, 1), k=1
        )[0]
        venceu = cor == cor_aposta
        premio = 30 if cor == "verde" else 10
        if venceu:
            await _premiar(ctx, premio)
            mensagem = f"{emoji('festa', '🎉')} Você ganhou **{premio} Roger Coins**!"
        else:
            mensagem = f"{emoji('triste', '😔')} A cor sorteada não foi a sua."
        await ctx.send(
            f"{mensagem}\nVocê escolheu **{cor_aposta}**. Saiu **{cor}**.",
            file=_arquivo(gerar_roleta(cor, cor_aposta, venceu), "roleta.png")
        )

    @bot.command(name="moeda", aliases=["caracoroa"])
    async def cara_ou_coroa(ctx, palpite=None):
        resultado = random.choice(("cara", "coroa"))
        palpite = {"heads": "cara", "tails": "coroa"}.get((palpite or "").lower(), (palpite or "").lower())
        if palpite in ("cara", "coroa"):
            acertou = palpite == resultado
            if acertou:
                await _premiar(ctx, 5)
                await ctx.send(f"{emoji('festa', '🎉')} Deu **{resultado}**. Você acertou e ganhou **5 Roger Coins**.")
            else:
                await ctx.send(f"{emoji('triste', '😔')} Deu **{resultado}**. Você não acertou desta vez.")
        else:
            await ctx.send(f"🪙 Deu **{resultado}**. Use `r!moeda cara` ou `r!moeda coroa` para apostar.")
