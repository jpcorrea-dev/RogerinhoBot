import random

NAIPES   = ["paus", "copas", "espadas", "ouros"]
VALORES  = ["4", "5", "6", "7", "Q", "J", "K", "A", "2", "3"]  # índice = força base (0=menor)

# Ordem de naipes para desempate de manilha (Paulista e Mineiro)
NAIPE_FORCA = {"paus": 4, "copas": 3, "espadas": 2, "ouros": 1}

# Manilhas fixas do Mineiro: 4♣ > 7♥ > A♠ > 7♦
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
    """Retorna lista embaralhada de (valor, naipe)."""
    deck = [(v, n) for n in NAIPES for v in VALORES]
    random.shuffle(deck)
    return deck


def forca_carta(carta, tipo: str, vira=None):
    """
    Retorna a força numérica de uma carta.
    tipo: 'paulista' ou 'mineiro'
    vira: (valor, naipe) — necessário só no paulista
    """
    valor, naipe = carta

    if tipo == "mineiro":
        if (valor, naipe) in FORCA_MANILHA_MINEIRO:
            return FORCA_MANILHA_MINEIRO[(valor, naipe)]
        return VALORES.index(valor)  # 0-9

    # ── Paulista ──────────────────────────────────────────────────────────────
    if vira is None:
        return VALORES.index(valor)

    # Manilha = próxima carta na hierarquia após o vira
    idx_vira    = VALORES.index(vira[0])
    idx_manilha = (idx_vira + 1) % len(VALORES)
    val_manilha = VALORES[idx_manilha]

    if valor == val_manilha:
        # Manilha — desempate por naipe
        return 10 + NAIPE_FORCA[naipe]  # 11 a 14

    return VALORES.index(valor)  # 0-9


def carta_nome(carta):
    """Ex: ('A', 'espadas') → 'A de espadas'"""
    return f"{carta[0]} de {carta[1]}"


def carta_arquivo(carta):
    """
    Retorna o nome do arquivo de imagem da carta.
    Ex: ('A', 'espadas') → 'A_espadas.png'
    Espera que as imagens fiquem em img/cartas/
    """
    return f"{carta[0]}_{carta[1]}.png"