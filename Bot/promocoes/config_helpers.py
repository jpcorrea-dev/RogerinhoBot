from economia.premium import verificar_premium


def _lista(row: dict, campo_array: str, campo_single: str) -> list:
    valor = row.get(campo_array)
    if valor:
        return [str(v) for v in valor if v]
    single = row.get(campo_single)
    return [str(single)] if single else []


async def resolver_canais_e_cargos(row: dict, prefixo: str):
    guild_id = row["guild_id"]
    canais  = _lista(row, f"canais_{prefixo}", f"canal_{prefixo}")
    cargos  = _lista(row, f"cargos_ping_{prefixo}", f"cargo_ping_{prefixo}")
    generos = row.get(f"filtro_generos_{prefixo}") or []

    pro = await verificar_premium(guild_id)
    if not pro:
        canais  = canais[:1]
        cargos  = cargos[:1]

    canais_ids = []
    for c in canais:
        try:
            canais_ids.append(int(c))
        except (TypeError, ValueError):
            continue

    return canais_ids, cargos, [g.lower() for g in generos]
