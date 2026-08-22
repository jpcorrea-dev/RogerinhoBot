import database

STATUS_ABERTOS = ("aguardando_pagamento", "aguardando_confirmacao")


async def buscar_produto(produto_id: int) -> dict | None:
    rows = await database.db_select("loja_produtos", {"id": produto_id})
    return rows[0] if rows else None


async def buscar_variacoes(produto_pai_id: int) -> list[dict]:
    """Lista as variações (P/M/G, planos, etc) de um produto-pai, só as ativas."""
    rows = await database.db_select("loja_produtos", {"produto_pai_id": produto_pai_id, "ativo": True})
    return rows or []


async def eh_produto_pai(produto: dict) -> bool:
    """True se esse produto tem variações cadastradas (não é vendido direto —
    quem compra escolhe uma variação primeiro)."""
    variacoes = await buscar_variacoes(produto["id"])
    return len(variacoes) > 0


async def buscar_pedido(pedido_id: int) -> dict | None:
    rows = await database.db_select("loja_pedidos", {"id": pedido_id})
    return rows[0] if rows else None


async def quantidade_reservada(produto_id: int) -> int:
    """Soma a quantidade de todos os pedidos ainda em aberto (aguardando
    pagamento ou aguardando confirmação) pra esse produto. Não mexe no
    estoque real — só usada pra calcular quanto ainda está disponível."""
    pedidos = await database.db_select("loja_pedidos", {"produto_id": produto_id})
    return sum(
        int(p.get("quantidade", 1)) for p in pedidos
        if p.get("status") in STATUS_ABERTOS
    )


async def estoque_disponivel(produto: dict) -> int | None:
    """None = ilimitado. Caso contrário, estoque real menos o que já está
    reservado em pedidos abertos (ainda não confirmados nem expirados)."""
    if produto.get("estoque") is None:
        return None
    reservado = await quantidade_reservada(produto["id"])
    return max(0, produto["estoque"] - reservado)
