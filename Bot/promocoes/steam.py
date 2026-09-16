import discord
import aiohttp
import asyncio
from discord.ext import tasks
from discord.ui import View, Button
import database
from i18n import t
from config import VERSAO
from promocoes.config_helpers import resolver_canais_e_cargos
from logs import logar_evento
from rate_limiter import rate_limiter
from utils.visual import cores, MARCA

def registrar_tasks(bot):

    async def buscar_featured(session):
        jogos = {}
        try:
            url = "https://store.steampowered.com/api/featuredcategories/?cc=br&l=brazilian"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                dados = await resp.json(content_type=None)
            for cat in ["specials", "top_sellers", "new_releases", "free_games"]:
                for item in dados.get(cat, {}).get("items", []):
                    if item.get("discount_percent", 0) > 0 or item.get("final_price", 0) == 0:
                        id_app = str(item.get("id", ""))
                        if id_app:
                            jogos[id_app] = item
        except Exception as e:
            print(f"⚠️ Erro featured: {e}")
        return jogos

    async def buscar_ids_em_promo(session):
        ids = []
        try:
            url = "https://store.steampowered.com/api/featuredcategories/?cc=br&l=brazilian&origin=https://store.steampowered.com"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                dados = await resp.json(content_type=None)
                for cat in dados:
                    if isinstance(dados[cat], dict):
                        for item in dados[cat].get("items", []):
                            id_app = item.get("id")
                            if id_app:
                                ids.append(str(id_app))
        except Exception as e:
            print(f"⚠️ Erro busca IDs: {e}")
        return ids

    async def buscar_precos_lote(session, ids_lote):
        jogos = {}
        for id_app in ids_lote:
            url = f"https://store.steampowered.com/api/appdetails?appids={id_app}&cc=br&l=brazilian&filters=price_overview,basic,content_descriptors,genres"
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    dados = await resp.json(content_type=None)
                    if not dados or not isinstance(dados, dict):
                        continue
                    info = dados.get(str(id_app))
                    if not info or not info.get("success"):
                        continue
                    data = info.get("data", {})

                    # --- FILTRO DE CONTEÚDO ADULTO CALIBRADO ---
                    NOTAS_BLOQUEADAS = ["adult only sexual content", "explicit sexual content"]
                    content_ids   = data.get("content_descriptors", {}).get("ids", [])
                    content_notes = (data.get("content_descriptors", {}).get("notes") or "").lower()
                    generos       = [g.get("description", "").lower() for g in data.get("genres", [])]

                    bloqueado = (
                        4 in content_ids 
                        or "hentai" in generos 
                        or any(n in content_notes for n in NOTAS_BLOQUEADAS)
                    )
                    
                    if bloqueado: continue
                    
                    if data.get("release_date", {}).get("coming_soon", False): continue
                    price = data.get("price_overview")
                    if not price:
                        if data.get("is_free"):
                            jogos[str(id_app)] = {
                                "id": int(id_app), "name": data.get("name",""),
                                "final_price": 0, "original_price": 0,
                                "discount_percent": 100,
                                "header_image": data.get("header_image",""),
                                "generos": generos
                            }
                        continue
                    if price.get("discount_percent", 0) > 0:
                        jogos[str(id_app)] = {
                            "id": int(id_app), "name": data.get("name",""),
                            "final_price": price.get("final", 0),
                            "original_price": price.get("initial", 0),
                            "discount_percent": price.get("discount_percent", 0),
                            "header_image": data.get("header_image",""),
                            "generos": generos
                        }
                await asyncio.sleep(0.3)
            except Exception as e:
                print(f"⚠️ Erro appdetails {id_app}: {e}")
                continue
        return jogos

    async def buscar_todos_jogos_em_promo():
        headers = {"User-Agent": "Mozilla/5.0"}
        async with aiohttp.ClientSession(headers=headers) as session:
            featured = await buscar_featured(session)
            todos_ids = await buscar_ids_em_promo(session)  
            todos_ids_unicos = list(set(list(featured.keys()) + todos_ids))
            jogos_busca = {}
            for i in range(0, len(todos_ids_unicos), 5):
                lote = todos_ids_unicos[i:i+5]
                resultado = await buscar_precos_lote(session, lote)
                jogos_busca.update(resultado)
                await asyncio.sleep(1)
        return list(jogos_busca.values())

    async def enviar_card_jogo(canal, jogo, guild_id, cargos_ids=None):
        nome   = jogo.get("name", "Jogo Desconhecido")
        id_app = jogo.get("id")
        link   = f"https://store.steampowered.com/app/{id_app}"
        imagem = jogo.get("header_image") or jogo.get("large_capsule_image")
        preco_original = jogo.get("original_price", 0)
        preco_final    = jogo.get("final_price", 0)
        desconto       = jogo.get("discount_percent", 0)
        
        view = View()
        view.add_item(Button(label=await t(guild_id, "botao_steam"), url=link))

        if preco_final == 0:
            embed = discord.Embed(title=nome, color=cores.SUCESSO)
            embed.add_field(name=await t(guild_id,"promo_por"), value=await t(guild_id,"promo_gratis"), inline=True)
            conteudo = await t(guild_id,"promo_corre")
        else:
            embed = discord.Embed(title=f"🔥 {nome} - {desconto}% OFF", url=link, color=cores.PRIMARIA)
            embed.add_field(name=await t(guild_id,"promo_de"), value=f"~~R$ {preco_original/100:.2f}~~", inline=True)
            embed.add_field(name=await t(guild_id,"promo_por"), value=f"**R$ {preco_final/100:.2f}**", inline=True)
            conteudo = None
        
        embed.set_thumbnail(url="https://logospng.org/download/steam/steam-512.png")
        
        if imagem: embed.set_image(url=imagem)
        embed.set_footer(text=f"{MARCA} • Econômico -- {VERSAO}", icon_url=bot.user.display_avatar.url)
        
        mencao = " ".join(f"<@&{cid}>" for cid in (cargos_ids or []) if cid) or None
        content_final = " ".join(filter(None, [mencao, conteudo])) or None
        await rate_limiter.acquire()  # garante espaçamento GLOBAL entre servidores
        await canal.send(content=content_final, embed=embed, view=view)

    async def processar_promos(guild_id, canais_ids, jogos_todos, cargos_ids=None, generos_permitidos=None):
        try:
            jogos = jogos_todos
            if generos_permitidos:
                jogos = [j for j in jogos if set(j.get("generos", [])) & set(generos_permitidos)]
            # print(f"🎮 Steam: {len(jogos)} jogos para guild {guild_id}")
            for jogo in jogos:
                id_app = jogo.get("id")
                if not id_app: continue
                id_jogo_str         = str(id_app)
                preco_novo_centavos = jogo.get("final_price", 0)
                nome_jogo           = jogo.get("name", "Jogo Desconhecido")
                rows = await database.db_select("promos", {"id_jogo": id_jogo_str, "guild_id": guild_id})
                if not rows:
                    for cid in canais_ids:
                        canal = bot.get_channel(cid)
                        if not canal:
                            continue
                        try:
                            await enviar_card_jogo(canal, jogo, guild_id, cargos_ids=cargos_ids)
                        except discord.Forbidden:
                            print(f"⚠️ Steam: sem permissão no canal {cid} (guild {guild_id}) — configure permissões do bot.")
                            await logar_evento(bot, guild_id, "❌ Erro na promoção Steam",
                                f"Sem permissão pra enviar mensagem em <#{cid}>. Verifique as permissões do bot nesse canal.")
                        except Exception as e:
                            print(f"❌ Steam: erro ao enviar card no canal {cid}: {e}")
                    await database.db_insert("promos", {
                        "id_jogo": id_jogo_str, "guild_id": guild_id,
                        "preco_visto": float(preco_novo_centavos), "nome_jogo": nome_jogo
                    }, upsert=True)
                else:
                    preco_antigo = int(rows[0]["preco_visto"])
                    if preco_novo_centavos < preco_antigo:
                        for cid in canais_ids:
                            canal = bot.get_channel(cid)
                            if not canal:
                                continue
                            try:
                                await enviar_card_jogo(canal, jogo, guild_id, cargos_ids=cargos_ids)
                            except discord.Forbidden:
                                print(f"⚠️ Steam: sem permissão no canal {cid} (guild {guild_id}) — configure permissões do bot.")
                                await logar_evento(bot, guild_id, "❌ Erro na promoção Steam",
                                    f"Sem permissão pra enviar mensagem em <#{cid}>. Verifique as permissões do bot nesse canal.")
                            except Exception as e:
                                print(f"❌ Steam: erro ao enviar card no canal {cid}: {e}")
                        await database.db_update("promos",
                            {"id_jogo": id_jogo_str, "guild_id": guild_id},
                            {"preco_visto": float(preco_novo_centavos)})
                    elif preco_novo_centavos > preco_antigo:
                        for cid in canais_ids:
                            canal = bot.get_channel(cid)
                            if not canal:
                                continue
                            try:
                                embed_fim = discord.Embed(
                                    title=await t(guild_id,"promo_fim_titulo"),
                                    description=(await t(guild_id,"promo_fim_desc")).format(
                                        nome=nome_jogo, p_ant=f"{preco_antigo/100:.2f}",
                                        p_novo=f"{preco_novo_centavos/100:.2f}"),
                                    color=cores.ERRO)
                                await rate_limiter.acquire()  # garante espaçamento GLOBAL entre servidores
                                await canal.send(embed=embed_fim)
                            except discord.Forbidden:
                                print(f"⚠️ Steam: sem permissão no canal {cid} (guild {guild_id}) — configure permissões do bot.")
                                await logar_evento(bot, guild_id, "❌ Erro na promoção Steam",
                                    f"Sem permissão pra enviar mensagem em <#{cid}>. Verifique as permissões do bot nesse canal.")
                            except Exception as e:
                                print(f"❌ Steam: erro ao enviar fim de promo no canal {cid}: {e}")
                        # Promoção acabou: remove a linha em vez de só atualizar.
                        # Se o jogo entrar em promoção de novo no futuro, é tratado
                        # como uma nova promoção — e a tabela `promos` para de
                        # crescer sem limite com jogos que já saíram de oferta.
                        await database.db_delete("promos",
                            {"id_jogo": id_jogo_str, "guild_id": guild_id})
        except Exception as e:
            print(f"❌ Erro processar_promos: {e}")

    @tasks.loop(hours=1)
    async def verificar_promos_pagas(especifico_canal=None):
        tarefas = [] # Correção crucial: definida aqui fora
        if especifico_canal:
            gid = str(especifico_canal.guild.id)
            cfg = await database.get_config(gid) or {}
            cargos = cfg.get("cargos_ping_steam") or ([cfg["cargo_ping_steam"]] if cfg.get("cargo_ping_steam") else [])
            jogos = await buscar_todos_jogos_em_promo()
            tarefas.append(processar_promos(gid, [especifico_canal.id], jogos, cargos_ids=cargos))
        else:
            jogos = await buscar_todos_jogos_em_promo()
            rows = await database.db_select("config_canais")
            for row in rows:
                tem_canal = row.get("canal_steam") or row.get("canais_steam")
                if tem_canal and row.get("steam_ativo", True) != False:
                    canais_ids, cargos_ids, generos = await resolver_canais_e_cargos(row, "steam")
                    if canais_ids:
                        tarefas.append(processar_promos(row["guild_id"], canais_ids, jogos,
                            cargos_ids=cargos_ids, generos_permitidos=generos))
        if tarefas:
            await asyncio.gather(*tarefas, return_exceptions=True)
            print(f"🎮 Steam: Promoções enviadas em {len(tarefas)} servidor(es).")

    bot.verificar_promos_pagas       = verificar_promos_pagas
    bot.verificar_jogos_gratis_steam = verificar_promos_pagas
    bot._processar_promos_steam      = processar_promos