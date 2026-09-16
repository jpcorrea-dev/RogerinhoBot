import os
import aiohttp
import discord
from discord.ext import tasks
import database
from economia.premium import verificar_premium
from utils.visual import cores

STEAM_KEY           = os.getenv("STEAM_API_KEY", "")
CHECK_INTERVAL_FREE = 30   # minutos — plano grátis
CHECK_INTERVAL_PRO  =  5   # minutos — Rogerinho Pro


# ── Steam: verifica se app está em promoção ───────────────────────────────────

async def _preco_steam(app_id: str) -> dict | None:
    """
    Retorna dict com info de preço ou None se não encontrou / erro.
    Keys: nome, preco_original, preco_atual, desconto, url
    """
    try:
        async with aiohttp.ClientSession() as s:
            url = (
                f"https://store.steampowered.com/api/appdetails"
                f"?appids={app_id}&cc=br&l=portuguese&filters=price_overview,basic"
            )
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json()

            info = data.get(str(app_id), {})
            if not info.get("success"):
                return None

            app_data = info.get("data", {})
            nome     = app_data.get("name", "")
            preco    = app_data.get("price_overview")

            if not preco:
                return None   # jogo gratuito ou sem preço

            desconto = preco.get("discount_percent", 0)
            if desconto <= 0:
                return None   # sem desconto

            return {
                "nome":             nome,
                "preco_original":   preco.get("initial_formatted", ""),
                "preco_atual":      preco.get("final_formatted", ""),
                "desconto":         desconto,
                "url":              f"https://store.steampowered.com/app/{app_id}/",
                "plataforma":       "steam",
                "imagem":           f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg",
            }
    except Exception as e:
        print(f"[WISHLIST] Erro Steam preco {app_id}: {e}")
    return None


async def _buscar_appid_por_nome(nome: str) -> str | None:
    """Fallback: busca AppID quando não foi salvo no cadastro."""
    try:
        async with aiohttp.ClientSession() as s:
            url = "https://api.steampowered.com/ISteamApps/GetAppList/v2/"
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=12)) as r:
                data = await r.json()
                apps = data.get("applist", {}).get("apps", [])
                nome_l = nome.lower()
                for app in apps:
                    if app.get("name", "").lower() == nome_l:
                        return str(app["appid"])
                for app in apps:
                    if nome_l in app.get("name", "").lower():
                        return str(app["appid"])
    except Exception:
        pass
    return None


# ── Epic: verifica promos ativas ──────────────────────────────────────────────

async def _promos_epic() -> list[dict]:
    """Retorna lista de jogos em promoção na Epic agora."""
    try:
        async with aiohttp.ClientSession() as s:
            url = (
                "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
                "?locale=pt-BR&country=BR&allowCountries=BR"
            )
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json()

        elementos = (
            data.get("data", {})
                .get("Catalog", {})
                .get("searchStore", {})
                .get("elements", [])
        )

        resultado = []
        for el in elementos:
            promos = el.get("promotions") or {}
            ofertas = (
                promos.get("promotionalOffers", [{}])[0]
                      .get("promotionalOffers", [])
                if promos.get("promotionalOffers") else []
            )
            if not ofertas:
                continue

            # Busca preço com desconto
            price_info = el.get("price", {}).get("totalPrice", {})
            desconto   = price_info.get("discountPrice", 0)
            original   = price_info.get("originalPrice", 0)

            if original == 0 or desconto >= original:
                continue  # gratuito ou sem desconto real

            pct = round((1 - desconto / original) * 100)
            if pct <= 0:
                continue

            slug = (
                el.get("productSlug")
                or el.get("urlSlug")
                or el.get("offerMappings", [{}])[0].get("pageSlug", "")
            )

            resultado.append({
                "nome":           el.get("title", ""),
                "preco_original": f"R$ {original/100:.2f}".replace(".", ","),
                "preco_atual":    f"R$ {desconto/100:.2f}".replace(".", ","),
                "desconto":       pct,
                "url":            f"https://store.epicgames.com/p/{slug}",
                "plataforma":     "epic",
                "imagem":         next(
                    (img["url"] for img in el.get("keyImages", [])
                     if img.get("type") in ("DieselStoreFrontWide", "OfferImageWide")),
                    ""
                ),
            })

        return resultado
    except Exception as e:
        print(f"[WISHLIST] Erro Epic promos: {e}")
        return []


# ── Embed de notificação ──────────────────────────────────────────────────────

def _embed_promo(jogo: dict, membro: discord.Member) -> discord.Embed:
    plat_nome  = "Steam" if jogo["plataforma"] == "steam" else "Epic Games"
    plat_emoji = "🎮" if jogo["plataforma"] == "steam" else "🎁"

    embed = discord.Embed(
        title=f"🔔  Jogo da sua Wishlist em promoção!",
        description=(
            f"{plat_emoji} **[{jogo['nome']}]({jogo['url']})** está em promoção na **{plat_nome}**!\n\u200b"
        ),
        color=cores.PREMIUM,
        url=jogo["url"]
    )
    embed.add_field(
        name="💰 Preço",
        value=(
            f"~~{jogo['preco_original']}~~  →  **{jogo['preco_atual']}**\n"
            f"🏷️ **{jogo['desconto']}% de desconto**"
        ),
        inline=False
    )
    if jogo.get("imagem"):
        embed.set_image(url=jogo["imagem"])

    embed.set_footer(
        text=f"Rogerinho Wishlist  •  {plat_nome}",
    )
    return embed


# ── Task principal ────────────────────────────────────────────────────────────

def registrar_task(bot):

    @tasks.loop(minutes=CHECK_INTERVAL_PRO)   # roda a cada 5 min; filtra grátis internamente
    async def monitorar_wishlist():
        try:
            todos = await database.db_select("wishlist", {"notificado": False})
        except Exception as e:
            print(f"[WISHLIST] Erro ao buscar itens: {e}")
            return

        if not todos:
            return

        import time as _time
        agora_min = int(_time.time()) // 60   # minuto atual

        promos_epic = await _promos_epic()
        epic_nomes  = {p["nome"].lower(): p for p in promos_epic}

        for item in todos:
            user_id   = item.get("user_id")
            guild_id  = item.get("guild_id")
            nome_jogo = item.get("nome_jogo", "")
            plat      = item.get("plataforma", "steam")
            app_id    = item.get("app_id")
            item_id   = item.get("id")

            # Pro: verifica a cada 5 min. Grátis: só nos ciclos múltiplos de 30 min
            is_pro = await verificar_premium(guild_id) if guild_id else False
            if not is_pro and (agora_min % CHECK_INTERVAL_FREE != 0):
                continue

            promo = None

            # ── Verifica promoção ──────────────────────────────────────────────
            if plat == "steam":
                if not app_id:
                    app_id = await _buscar_appid_por_nome(nome_jogo)
                    if app_id:
                        await database.db_update(
                            "wishlist", {"id": item_id}, {"app_id": app_id})
                if app_id:
                    promo = await _preco_steam(app_id)

            elif plat == "epic":
                promo = epic_nomes.get(nome_jogo.lower())

            if not promo:
                continue   # não está em promoção

            # A pessoa pode ter marcado "só avisar quando ficar 100% grátis"
            # ao adicionar o item pelo dashboard — nesse caso, ignora
            # descontos que não sejam totais.
            if item.get("so_gratis") and promo.get("desconto", 0) < 100:
                continue

            # ── Busca guild e canal ────────────────────────────────────────────
            guild = bot.get_guild(int(guild_id)) if guild_id else None
            if not guild:
                continue

            membro = guild.get_member(int(user_id))
            if not membro:
                continue

            embed = _embed_promo(promo, membro)

            # ── DM ────────────────────────────────────────────────────────────
            try:
                dm_embed = embed.copy()
                dm_embed.description = (
                    f"Ei {membro.display_name}! Um jogo da sua wishlist entrou em promoção 👇\n\u200b"
                )
                await membro.send(embed=dm_embed)
            except discord.Forbidden:
                pass   # DM fechada — tudo bem, ainda posta no canal

            # ── Canal de promos do servidor ───────────────────────────────────
            try:
                cfg      = await database.get_config(guild_id)
                canal_id = cfg.get("canal_steam") if cfg else None
                if canal_id:
                    canal = bot.get_channel(int(canal_id))
                    if canal:
                        canal_embed = embed.copy()
                        canal_embed.description = (
                            f"{membro.mention} um jogo da sua wishlist entrou em promoção! 🔔\n\u200b"
                        )
                        await canal.send(embed=canal_embed)
            except Exception as e:
                print(f"[WISHLIST] Erro ao postar canal: {e}")

            # ── Marca como notificado ─────────────────────────────────────────
            await database.db_update("wishlist", {"id": item_id}, {"notificado": True})

    bot.monitorar_wishlist = monitorar_wishlist
