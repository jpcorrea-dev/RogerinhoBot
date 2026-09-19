import random

NAIPES = ["paus", "copas", "espadas", "ouros"]
VALORES = ["4", "5", "6", "7", "Q", "J", "K", "A", "2", "3"]

NAIPE_FORCA = {"paus": 4, "copas": 3, "espadas": 2, "ouros": 1}

MANILHAS_MINEIRO = [
    ("4", "paus"),
    ("7", "copas"),
    ("A", "espadas"),
    ("7", "ouros"),
]
FORCA_MANILHA_MINEIRO = {
    ("4", "paus"):    14,
    ("7", "copas"):   13,
    ("A", "espadas"): 12,
    ("7", "ouros"):   11,
}


def criar_baralho():
    deck = [(v, n) for n in NAIPES for v in VALORES]
    random.shuffle(deck)
    return deck


def forca_carta(carta, tipo: str, vira=None):
    valor, naipe = carta

    if tipo == "mineiro":
        if (valor, naipe) in FORCA_MANILHA_MINEIRO:
            return FORCA_MANILHA_MINEIRO[(valor, naipe)]

    if vira is None:
        return VALORES.index(valor)

    idx_vira    = VALORES.index(vira[0])
    idx_manilha = (idx_vira + 1) % len(VALORES)
    val_manilha = VALORES[idx_manilha]

    if valor == val_manilha:
        return 10 + NAIPE_FORCA[naipe]



def carta_nome(carta):
    return f"{carta[0]} de {carta[1]}"


def carta_arquivo(carta):
    return f"{carta[0]}_{carta[1]}.png"