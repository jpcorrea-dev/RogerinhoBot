import database
from datetime import datetime, timezone

STATUS_ABERTOS = ("aguardando_pagamento", "aguardando_confirmacao")
STATUS_CONFIRMADOS = ("confirmado", "entregue")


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


# ── Carrinho: vários produtos no mesmo ticket ────────────────────────────────

async def pedidos_do_ticket(canal_ticket_id: int | str) -> list[dict]:
    """Todos os itens (pedidos) que já passaram por esse ticket, mais recente por último."""
    rows = await database.db_select("loja_pedidos", {"canal_ticket_id": str(canal_ticket_id)})
    return sorted(rows or [], key=lambda p: p.get("id", 0))


async def produtos_comprariveis(guild_id: int | str) -> list[dict]:
    """Produtos que dá pra comprar direto (exclui os 'produto-pai' que só
    servem de container pras variações — esses aparecem só através do
    seletor de variação, nunca como item avulso do carrinho)."""
    todos = await database.db_select("loja_produtos", {"guild_id": str(guild_id), "ativo": True}) or []
    ids_com_filhos = {p["produto_pai_id"] for p in todos if p.get("produto_pai_id")}
    return [p for p in todos if p["id"] not in ids_com_filhos]


# ── Limite de compra por pessoa ──────────────────────────────────────────────

async def quantidade_comprada_pelo_usuario(produto_id: int, user_id: int | str) -> int:
    """Soma quanto esse usuário já comprou (pago/entregue) desse produto —
    usado pra aplicar o limite por pessoa, se configurado."""
    pedidos = await database.db_select("loja_pedidos", {"produto_id": produto_id, "user_id": str(user_id)})
    return sum(
        int(p.get("quantidade", 1)) for p in pedidos
        if p.get("status") in STATUS_CONFIRMADOS
    )


async def checar_limite_pessoa(produto: dict, user_id: int | str, quantidade: int) -> str | None:
    """Retorna None se pode comprar, ou uma mensagem de erro se estourar o
    limite por pessoa configurado nesse produto."""
    limite = produto.get("limite_por_pessoa")
    if not limite:
        return None
    ja_comprou = await quantidade_comprada_pelo_usuario(produto["id"], user_id)
    if ja_comprou + quantidade > limite:
        restante = max(0, limite - ja_comprou)
        if restante == 0:
            return f"❌ Você já atingiu o limite de {limite} unidade(s) desse produto por pessoa."
        return f"❌ Você só pode comprar mais {restante} unidade(s) desse produto (limite de {limite} por pessoa)."
    return None


# ── Cupom de desconto ─────────────────────────────────────────────────────────

async def buscar_cupom(guild_id: int | str, codigo: str) -> dict | None:
    rows = await database.db_select("loja_cupons", {"guild_id": str(guild_id), "codigo": codigo.strip().upper()})
    return rows[0] if rows else None


async def validar_cupom(guild_id: int | str, codigo: str, valor_centavos: int):
    """Valida o cupom e devolve (cupom_dict, novo_valor_centavos, None) se ok,
    ou (None, valor_centavos, motivo_do_erro) se não puder ser usado."""
    cupom = await buscar_cupom(guild_id, codigo)
    if not cupom:
        return None, valor_centavos, "Cupom não encontrado."
    if not cupom.get("ativo"):
        return None, valor_centavos, "Esse cupom não está mais ativo."
    validade = cupom.get("validade")
    if validade:
        try:
            venceu = datetime.fromisoformat(validade.replace("Z", "+00:00"))
            if datetime.now(timezone.utc) > venceu:
                return None, valor_centavos, "Esse cupom expirou."
        except Exception:
            pass
    limite_uso = cupom.get("limite_uso")
    if limite_uso is not None and cupom.get("usos", 0) >= limite_uso:
        return None, valor_centavos, "Esse cupom já atingiu o limite de usos."

    if cupom["tipo"] == "percentual":
        desconto = round(valor_centavos * (cupom["valor"] / 100))
    else:
        desconto = cupom["valor"]
    novo_valor = max(0, valor_centavos - desconto)
    return cupom, novo_valor, None


async def registrar_uso_cupom(cupom_id: int):
    cupom = (await database.db_select("loja_cupons", {"id": cupom_id}) or [None])[0]
    if not cupom:
        return
    await database.db_update("loja_cupons", {"id": cupom_id}, {"usos": cupom.get("usos", 0) + 1})
