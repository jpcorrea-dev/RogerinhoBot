from economia.premium import verificar_premium


def _lista(row: dict, campo_array: str, campo_single: str) -> list:
    """Lê um campo array; se vazio, cai pro campo antigo (single) como fallback."""
    valor = row.get(campo_array)
    if valor:
        return [str(v) for v in valor if v]
    single = row.get(campo_single)
    return [str(single)] if single else []


async def resolver_canais_e_cargos(row: dict, prefixo: str):
    """
    prefixo: 'steam' ou 'epic'

    Retorna (canais_ids: list[int], cargos_ids: list[str], generos_permitidos: list[str]).

    Regras de plano:
      - Free: no máximo 1 canal + 1 cargo (mesmo se houver mais salvos —
        acontece se o Pro expirar com configuração de vários já salva).
      - Pro: sem limite, e filtro de gêneros liberado (Steam apenas).
    """
    guild_id = row["guild_id"]
    canais  = _lista(row, f"canais_{prefixo}", f"canal_{prefixo}")
    cargos  = _lista(row, f"cargos_ping_{prefixo}", f"cargo_ping_{prefixo}")
    generos = row.get(f"filtro_generos_{prefixo}") or []

    pro = await verificar_premium(guild_id)
    if not pro:
        canais  = canais[:1]
        cargos  = cargos[:1]
        generos = []  # filtro de gênero é exclusivo Pro

    canais_ids = []
    for c in canais:
        try:
            canais_ids.append(int(c))
        except (TypeError, ValueError):
            continue

    return canais_ids, cargos, [g.lower() for g in generos]
