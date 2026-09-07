import json
import os
import discord

_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "emojis_config.json"
)

_cache = None


def _carregar():
    global _cache
    if _cache is None:
        try:
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception as e:
            print(f"[EMOJIS] Não consegui carregar emojis_config.json: {e}")
            _cache = {}
    return _cache


def recarregar():
    """Força reler o emojis_config.json do disco (útil após editar sem reiniciar o bot)."""
    global _cache
    _cache = None
    return _carregar()


def emoji(chave: str, fallback: str = "") -> str:
    """Retorna o emoji customizado para uso dentro de textos e embeds."""
    dados = _carregar().get(chave)
    if dados and dados.get("id") and dados.get("nome"):
        return f"<:{dados['nome']}:{dados['id']}>"
    return fallback


async def reagir(mensagem: discord.Message, chave: str, fallback: str = None):
    """
    Reage numa mensagem com o emoji customizado do Rogerinho correspondente a `chave`
    (ex: "feliz", "furioso", "confuso" — veja emojis_config.json pra lista completa).

    Se o emoji ainda não tiver sido cadastrado (id nulo em emojis_config.json) ou a
    reação falhar por qualquer motivo, cai pro `fallback` (um emoji unicode comum),
    se algum for passado — assim nunca quebra o fluxo do comando por causa disso.
    """
    config = _carregar()
    dados  = config.get(chave)

    if dados and dados.get("id"):
        try:
            emoji = discord.PartialEmoji(name=dados["nome"], id=int(dados["id"]))
            await mensagem.add_reaction(emoji)
            return
        except Exception as e:
            print(f"[EMOJIS] Falha ao reagir com '{chave}' (id={dados.get('id')}): {e}")

    if fallback:
        try:
            await mensagem.add_reaction(fallback)
        except Exception:
            pass
