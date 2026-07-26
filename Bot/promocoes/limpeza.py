import aiohttp
import asyncio
import database


def _parece_steam(id_jogo: str) -> bool:
    """IDs da Steam são sempre numéricos (appid); IDs da Epic são strings
    alfanuméricas (hex/UUID). Usamos isso pra decidir qual checagem aplicar,
    já que a tabela `promos` não guarda a plataforma de cada linha."""
    return id_jogo.isdigit()


async def _ainda_em_promocao_steam(session: aiohttp.ClientSession, id_app: str) -> bool:
    """True se o app ainda estiver com desconto ativo ou for grátis."""
    url = (f"https://store.steampowered.com/api/appdetails?appids={id_app}"
           f"&cc=br&l=brazilian&filters=price_overview,basic")
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            dados = await resp.json(content_type=None)
            info = dados.get(str(id_app)) if dados else None
            if not info or not info.get("success"):
                # jogo removido da loja / appid inválido -> pode limpar
                return False
            data = info.get("data", {})
            if data.get("is_free"):
                return True
            price = data.get("price_overview")
            return bool(price and price.get("discount_percent", 0) > 0)
    except Exception as e:
        print(f"⚠️ Erro checar promo Steam {id_app}: {e}")
        return True  # em caso de erro de rede, não arrisca apagar


async def ids_gratis_epic_atuais() -> set:
    """Busca a lista de jogos atualmente grátis na Epic Games Store."""
    url = ("https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
           "?locale=pt-BR&country=BR&allowCountries=BR")
    ids_gratis = set()
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as r:
                dados_api = await r.json()
                jogos = dados_api["data"]["Catalog"]["searchStore"]["elements"]
                ids_gratis = ids_gratis_epic_de_lista(jogos)
    except Exception as e:
        print(f"⚠️ Erro ao buscar grátis Epic: {e}")
    return ids_gratis


def ids_gratis_epic_de_lista(jogos: list) -> set:
    """Extrai os IDs atualmente grátis de uma lista já obtida da API da Epic
    (evita uma segunda chamada quando quem chama já tem a lista em mãos)."""
    ids_gratis = set()
    for jogo in jogos:
        promos = jogo.get("promotions")
        if not promos or not promos.get("promotionalOffers"):
            continue
        ofertas = promos["promotionalOffers"][0]["promotionalOffers"]
        is_free = any(o["discountSetting"]["discountPercentage"] == 0 for o in ofertas)
        if is_free:
            ids_gratis.add(str(jogo["id"]))
    return ids_gratis


async def limpar_epic_por_lista(jogos_atuais: list) -> int:
    """Remove da tabela `promos` as entradas Epic (id não-numérico) cujo jogo
    não está mais na lista atual de grátis. Pensado pra rodar 1x por ciclo da
    task `verificar_epic_gratis`, reaproveitando a lista já buscada da API."""
    ids_atuais = ids_gratis_epic_de_lista(jogos_atuais)
    todas = await database.db_select("promos")
    removidos = 0
    for row in todas:
        id_jogo = row["id_jogo"]
        if _parece_steam(id_jogo):
            continue
        if id_jogo not in ids_atuais:
            await database.db_delete("promos", {"id_jogo": id_jogo, "guild_id": row["guild_id"]})
            removidos += 1
    return removidos


async def limpar_promos_de_guild(guild_id: str) -> int:
    """Remove todas as linhas de `promos` de um servidor específico.
    Usado quando o bot é removido de um servidor."""
    rows = await database.db_select("promos", {"guild_id": guild_id})
    for row in rows:
        await database.db_delete("promos", {"id_jogo": row["id_jogo"], "guild_id": guild_id})
    return len(rows)


async def limpar_tabela_promos(bot) -> tuple[int, int, int]:
    """
    Limpeza completa (pontual) da tabela `promos`:
      1) Remove entradas de servidores que não têm mais o bot.
      2) Remove promoções Steam que já não estão mais em oferta.
      3) Remove jogos grátis da Epic que já saíram do catálogo grátis atual.

    Retorna (removidos_guild, removidos_steam, removidos_epic).
    """
    todas = await database.db_select("promos")
    guild_ids_ativos = {str(g.id) for g in bot.guilds}

    removidos_guild = 0
    restantes = []
    for row in todas:
        if row["guild_id"] not in guild_ids_ativos:
            await database.db_delete("promos", {"id_jogo": row["id_jogo"], "guild_id": row["guild_id"]})
            removidos_guild += 1
        else:
            restantes.append(row)

    ids_gratis_epic = await ids_gratis_epic_atuais()

    removidos_steam = 0
    removidos_epic = 0
    headers = {"User-Agent": "Mozilla/5.0"}
    async with aiohttp.ClientSession(headers=headers) as session:
        for row in restantes:
            id_jogo = row["id_jogo"]
            if _parece_steam(id_jogo):
                ainda_ativo = await _ainda_em_promocao_steam(session, id_jogo)
                await asyncio.sleep(0.3)
                if not ainda_ativo:
                    await database.db_delete("promos", {"id_jogo": id_jogo, "guild_id": row["guild_id"]})
                    removidos_steam += 1
            else:
                if id_jogo not in ids_gratis_epic:
                    await database.db_delete("promos", {"id_jogo": id_jogo, "guild_id": row["guild_id"]})
                    removidos_epic += 1

    return removidos_guild, removidos_steam, removidos_epic
