"""
utils/visual.py
────────────────
Kit visual central do Rogerinho — a "identidade" do bot em um único lugar.

Tema: Neon Arcade 🕹️ — roxo vibrante + azul neon, com toques de rosa/verde
neon para status. A ideia é que QUALQUER embed do bot, não importa o módulo,
tenha a mesma cara: cores consistentes, rodapé com a marca e um toque
"gamer" nos textos.

Uso básico:

    from utils.visual import cores, base, sucesso, erro, aviso, info, premium

    embed = base(
        titulo="Meu título",
        descricao="Minha descrição",
        autor=ctx.author,
        bot=bot,
    )

    embed = sucesso("Feito!", "Deu tudo certo.", autor=ctx.author, bot=bot)
"""

import discord
from utils.emojis import emoji


# ──────────────────────────────────────────────────────────────────────────
# 🎨 Paleta "Neon Arcade"
# ──────────────────────────────────────────────────────────────────────────
class cores:
    ROXO        = 0x9D4EDD   # cor principal da marca
    ROXO_ESCURO = 0x5A189A
    AZUL_NEON   = 0x00E5FF   # links, info, destaques "frios"
    VERDE_NEON  = 0x39FF88   # sucesso
    ROSA_NEON   = 0xFF3B6B   # erro / perigo
    AMARELO     = 0xFFD60A   # aviso
    DOURADO     = 0xFFB800   # premium / VIP

    PRIMARIA = ROXO
    SUCESSO  = VERDE_NEON
    ERRO     = ROSA_NEON
    AVISO    = AMARELO
    INFO     = AZUL_NEON
    PREMIUM  = DOURADO


# Linha decorativa usada para separar seções dentro de uma descrição de embed
LINHA = "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"

# Assinatura padrão que aparece no rodapé de (quase) todo embed do bot.
# IMPORTANTE: rodapé de embed NÃO renderiza emoji personalizado (limitação
# do próprio Discord — só mostra o código bruto como texto). Por isso aqui
# usamos só o emoji unicode; o mascote customizado aparece em título/campos,
# onde ele realmente é exibido como imagem.
MARCA = "🕹️ Rogerinho Bot"


def _nome(autor) -> str:
    """Pega display_name de Member/User de forma segura."""
    return getattr(autor, "display_name", None) or getattr(autor, "name", "alguém")


def rodape_padrao(embed: discord.Embed, *, autor=None, extra: str = None, bot=None):
    """Aplica o rodapé com a marca do bot + (opcional) quem pediu o comando."""
    texto = MARCA
    if extra:
        texto = f"{MARCA} • {extra}"
    elif autor is not None:
        texto = f"{MARCA} • Pedido por {_nome(autor)}"

    icon = autor.display_avatar.url if autor is not None else (
        bot.user.display_avatar.url if bot is not None else None
    )
    embed.set_footer(text=texto, icon_url=icon)
    return embed


def base(titulo: str = None, descricao: str = None, *, cor: int = cores.PRIMARIA,
          autor=None, bot=None, rodape_extra: str = None, thumbnail: bool = True) -> discord.Embed:
    """
    Cria um embed já com a cara do bot: cor da paleta, rodapé com marca e,
    se um `bot` for passado, o avatar dele como thumbnail (identidade visual
    mesmo em embeds sem conteúdo de usuário).
    """
    embed = discord.Embed(title=titulo, description=descricao, color=cor)
    if bot is not None and thumbnail:
        embed.set_thumbnail(url=bot.user.display_avatar.url)
    rodape_padrao(embed, autor=autor, extra=rodape_extra, bot=bot)
    return embed


def sucesso(titulo: str, descricao: str = None, **kw) -> discord.Embed:
    return base(f"{emoji('confirmado', '✅')} {titulo}", descricao, cor=cores.SUCESSO, **kw)


def erro(titulo: str, descricao: str = None, **kw) -> discord.Embed:
    return base(f"{emoji('reprovado', '❌')} {titulo}", descricao, cor=cores.ERRO, **kw)


def aviso(titulo: str, descricao: str = None, **kw) -> discord.Embed:
    return base(f"{emoji('receoso', '⚠️')} {titulo}", descricao, cor=cores.AVISO, **kw)


def info(titulo: str, descricao: str = None, **kw) -> discord.Embed:
    return base(f"{emoji('pensando', 'ℹ️')} {titulo}", descricao, cor=cores.INFO, **kw)


def premium(titulo: str, descricao: str = None, **kw) -> discord.Embed:
    return base(f"👑 {titulo}", descricao, cor=cores.PREMIUM, **kw)
