import time
import aiohttp
import discord
from discord.ext import tasks
import database
import os

STEAM_KEY      = os.getenv("STEAM_API_KEY", "")
CHECK_INTERVAL = 15   # minutos


# ── Steam API ─────────────────────────────────────────────────────────────────

async def buscar_conquistas_recentes(steam_id: str) -> list:
    """
    Retorna lista de conquistas recentes do usuário via GetRecentlyPlayedGames
    + GetPlayerAchievements por jogo.
    Filtra apenas as desbloqueadas após a última verificação.
    """
    if not STEAM_KEY:
        return []

    novas = []
    try:
        async with aiohttp.ClientSession() as session:
            # Jogos recentes (últimas 2 semanas)
            url_jogos = (
                f"https://api.steampowered.com/IPlayerService/GetRecentlyPlayedGames/v1/"
                f"?key={STEAM_KEY}&steamid={steam_id}&count=5"
            )
            async with session.get(url_jogos, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json()
                jogos = data.get("response", {}).get("games", [])

            for jogo in jogos:
                app_id = jogo.get("appid")
                if not app_id:
                    continue

                url_ach = (
                    f"https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"
                    f"?key={STEAM_KEY}&steamid={steam_id}&appid={app_id}&l=portuguese"
                )
                async with session.get(url_ach, timeout=aiohttp.ClientTimeout(total=10)) as r2:
                    if r2.status != 200:
                        continue
                    ach_data = await r2.json()

                playerstats = ach_data.get("playerstats", {})
                if not playerstats.get("success"):
                    continue

                nome_jogo    = playerstats.get("gameName", f"App {app_id}")
                conquistas   = playerstats.get("achievements", [])

                for ach in conquistas:
                    if ach.get("achieved") != 1:
                        continue
                    unlock_time = int(ach.get("unlocktime", 0))
                    if unlock_time == 0:
                        continue

                    novas.append({
                        "app_id":       app_id,
                        "nome_jogo":    nome_jogo,
                        "apiname":      ach.get("apiname", ""),
                        "nome":         ach.get("name", "Conquista"),
                        "descricao":    ach.get("description", ""),
                        "unlock_time":  unlock_time,
                    })

    except Exception as e:
        print(f"[STEAM CONQUISTAS] Erro buscar conquistas {steam_id}: {e}")

    return novas


async def buscar_icone_conquista(app_id: int, apiname: str) -> str:
    """Tenta buscar o ícone da conquista via GetSchemaForGame."""
    if not STEAM_KEY:
        return ""
    try:
        async with aiohttp.ClientSession() as s:
            url = (
                f"https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/"
                f"?key={STEAM_KEY}&appid={app_id}&l=portuguese"
            )
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                data = await r.json()
                achs = (data.get("game", {})
                           .get("availableGameStats", {})
                           .get("achievements", []))
                for a in achs:
                    if a.get("name") == apiname:
                        return a.get("icon", "")
    except Exception:
        pass
    return ""


# ── Task principal ────────────────────────────────────────────────────────────

def registrar_task(bot):

    @tasks.loop(minutes=CHECK_INTERVAL)
    async def monitorar_conquistas():
        if not STEAM_KEY:
            return

        try:
            perfis = await database.db_select("steam_perfis")
        except Exception as e:
            print(f"[STEAM CONQUISTAS] Erro ao buscar perfis: {e}")
            return

        for perfil_row in perfis:
            user_id            = perfil_row.get("user_id")
            steam_id           = perfil_row.get("steam_id")
            ultima_conquista   = perfil_row.get("ultima_conquista_id") or ""
            ultima_verificacao = int(perfil_row.get("ultima_verificacao") or 0)

            if not steam_id:
                continue

            try:
                conquistas = await buscar_conquistas_recentes(steam_id)
            except Exception as e:
                print(f"[STEAM CONQUISTAS] Erro {steam_id}: {e}")
                continue

            # Ordena por unlock_time crescente
            conquistas.sort(key=lambda x: x["unlock_time"])

            novas_para_postar = [
                c for c in conquistas
                if c["unlock_time"] > ultima_verificacao
                and c["apiname"] != ultima_conquista
            ]

            if not novas_para_postar:
                continue

            # Atualiza ultima_verificacao
            agora = int(time.time())
            ultima_nova = novas_para_postar[-1]
            await database.db_update(
                "steam_perfis",
                {"user_id": user_id},
                {
                    "ultima_conquista_id": ultima_nova["apiname"],
                    "ultima_verificacao":  agora,
                }
            )

            # Descobre em quais guilds o usuário está e qual canal de conquistas usar
            for guild in bot.guilds:
                membro = guild.get_member(int(user_id))
                if not membro:
                    continue

                # Busca canal configurado (reutiliza canal de promos Steam ou canal de conquistas)
                cfg = await database.get_config(str(guild.id))
                canal_id = (
                    cfg.get("canal_conquistas_steam")
                    or cfg.get("canal_steam")
                ) if cfg else None

                if not canal_id:
                    continue

                canal = bot.get_channel(int(canal_id))
                if not canal:
                    continue

                # Posta cada conquista nova (máx 3 por ciclo para não spammar)
                for conquista in novas_para_postar[:3]:
                    try:
                        icone_url = await buscar_icone_conquista(
                            conquista["app_id"], conquista["apiname"]
                        )

                        embed = discord.Embed(
                            title=f"🏆  Nova conquista desbloqueada!",
                            description=(
                                f"{membro.mention} desbloqueou uma conquista em "
                                f"**{conquista['nome_jogo']}**"
                            ),
                            color=0xFFD700
                        )
                        embed.add_field(
                            name=f"🎖  {conquista['nome']}",
                            value=conquista["descricao"] or "_Sem descrição_",
                            inline=False
                        )
                        if icone_url:
                            embed.set_thumbnail(url=icone_url)

                        embed.set_author(
                            name=membro.display_name,
                            icon_url=membro.display_avatar.url
                        )
                        embed.set_footer(
                            text=f"Rogerinho Steam  •  {conquista['nome_jogo']}",
                            icon_url="https://upload.wikimedia.org/wikipedia/commons/8/83/Steam_icon_logo.svg"
                        )

                        await canal.send(embed=embed)

                    except discord.Forbidden:
                        print(f"[STEAM CONQUISTAS] Sem permissão canal {canal_id} guild {guild.id}")
                    except Exception as e:
                        print(f"[STEAM CONQUISTAS] Erro ao postar conquista: {e}")

    bot.monitorar_conquistas = monitorar_conquistas
