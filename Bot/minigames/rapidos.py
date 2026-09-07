import asyncio
import random

from discord.ext import commands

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