import database
from datetime import datetime, timezone

STATUS_ABERTOS = ("aguardando_pagamento", "aguardando_confirmacao")
STATUS_CONFIRMADOS = ("confirmado", "entregue")


async def buscar_produto(produto_id: int) -> dict | None:
    rows = await database.db_select("loja_produtos", {"id": produto_id})
    return rows[0] if rows else None


async def buscar_variacoes(produto_pai_id: int) -> list[dict]:
    rows = await database.db_select("loja_produtos", {"produto_pai_id": produto_pai_id, "ativo": True})
    return rows or []


async def eh_produto_pai(produto: dict) -> bool:
    variacoes = await buscar_variacoes(produto["id"])
    return len(variacoes) > 0


async def buscar_pedido(pedido_id: int) -> dict | None:
    rows = await database.db_select("loja_pedidos", {"id": pedido_id})
    return rows[0] if rows else None


async def quantidade_reservada(produto_id: int) -> int:
    pedidos = await database.db_select("loja_pedidos", {"produto_id": produto_id})
    return sum(
        int(p.get("quantidade", 1)) for p in pedidos
        if p.get("status") in STATUS_ABERTOS
    )


async def estoque_disponivel(produto: dict) -> int | None:
    if produto.get("estoque") is None:
        return None
    reservado = await quantidade_reservada(produto["id"])
    return max(0, produto["estoque"] - reservado)



async def pedidos_do_ticket(canal_ticket_id: int | str) -> list[dict]:
    rows = await database.db_select("loja_pedidos", {"canal_ticket_id": str(canal_ticket_id)})
    return sorted(rows or [], key=lambda p: p.get("id", 0))


async def produtos_comprariveis(guild_id: int | str) -> list[dict]:
    todos = await database.db_select("loja_produtos", {"guild_id": str(guild_id), "ativo": True}) or []
    ids_com_filhos = {p["produto_pai_id"] for p in todos if p.get("produto_pai_id")}
    return [p for p in todos if p["id"] not in ids_com_filhos]



async def quantidade_comprada_pelo_usuario(produto_id: int, user_id: int | str) -> int:
    pedidos = await database.db_select("loja_pedidos", {"produto_id": produto_id, "user_id": str(user_id)})
    return sum(
        int(p.get("quantidade", 1)) for p in pedidos
        if p.get("status") in STATUS_CONFIRMADOS
    )


async def checar_limite_pessoa(produto: dict, user_id: int | str, quantidade: int) -> str | None:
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



async def buscar_cupom(guild_id: int | str, codigo: str) -> dict | None:
    rows = await database.db_select("loja_cupons", {"guild_id": str(guild_id), "codigo": codigo.strip().upper()})
    return rows[0] if rows else None


async def validar_cupom(guild_id: int | str, codigo: str, valor_centavos: int):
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
