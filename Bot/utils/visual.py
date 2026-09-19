
import discord
from utils.emojis import emoji


class cores:
    ROXO_ESCURO = 0x5A189A
    VERDE_NEON = 0x39FF14
    ROSA_NEON = 0xFF1493
    AMARELO = 0xFFD700
    AZUL_NEON = 0x00FFFF
    DOURADO = 0xFFD700

    PRIMARIA = ROXO_ESCURO
    SUCESSO  = VERDE_NEON
    ERRO     = ROSA_NEON
    AVISO    = AMARELO
    INFO     = AZUL_NEON
    PREMIUM  = DOURADO


LINHA = "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"

MARCA = "🕹️ Rogerinho Bot"


def _nome(autor) -> str:
    return getattr(autor, "display_name", None) or getattr(autor, "name", "alguém")


def rodape_padrao(embed: discord.Embed, *, autor=None, extra: str = None, bot=None):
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
