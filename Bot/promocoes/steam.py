import discord
import aiohttp
import asyncio
from discord.ext import tasks
from discord.ui import View, Button
import database
from i18n import t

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
            url = f"https://store.steampowered.com/api/appdetails?appids={id_app}&cc=br&l=brazilian&filters=price_overview,basic,content_descriptors"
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
                    # Mantemos apenas o que é exclusivo de jogos pornográficos
                    NOTAS_BLOQUEADAS = [
                        "adult only sexual content",
                        "explicit sexual content"
                    ]
                    
                    content_ids   = data.get("content_descriptors", {}).get("ids", [])
                    content_notes = (data.get("content_descriptors", {}).get("notes") or "").lower()
                    generos       = [g.get("description", "").lower() for g in data.get("genres", [])]

                    # Explicação técnica:
                    # 4: ID da Steam para 'Explicit Sexual Content' (O selo 'Adult Only')
                    # 'hentai': Filtra por gênero/tag direta
                    # NOTAS_BLOQUEADAS: Filtra as frases que você viu que aparecem antes do jogo
                    bloqueado = (
                        4 in content_ids 
                        or "hentai" in generos 
                        or any(n in content_notes for n in NOTAS_BLOQUEADAS)
                    )
                    
                    if bloqueado:
                        print(f"🔞 Jogo bloqueado (ID {id_app}): {data.get('name')}")
                        continue
                    # ---------------------------------
                    
                    if data.get("release_date", {}).get("coming_soon", False):
                        continue
                    price = data.get("price_overview")
                    if not price:
                        if data.get("is_free"):
                            jogos[str(id_app)] = {
                                "id": int(id_app), "name": data.get("name",""),
                                "final_price": 0, "original_price": 0,
                                "discount_percent": 100,
                                "header_image": data.get("header_image","")
                            }
                        continue
                    if price.get("discount_percent", 0) > 0:
                        jogos[str(id_app)] = {
                            "id": int(id_app), "name": data.get("name",""),
                            "final_price": price.get("final", 0),
                            "original_price": price.get("initial", 0),
                            "discount_percent": price.get("discount_percent", 0),
                            "header_image": data.get("header_image","")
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
            
            # Unifica os IDs garantindo que todos passem pelo filtro do buscar_precos_lote
            todos_ids_unicos = list(set(list(featured.keys()) + todos_ids))
            
            jogos_busca = {}
            for i in range(0, len(todos_ids_unicos), 5):
                lote = todos_ids_unicos[i:i+5]
                resultado = await buscar_precos_lote(session, lote)
                jogos_busca.update(resultado)
                await asyncio.sleep(1)
                
        return list(jogos_busca.values())

    async def enviar_card_jogo(canal, jogo, guild_id):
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
            embed = discord.Embed(title=nome, color=0xFFD700)
            embed.add_field(name=await t(guild_id,"promo_por"), value=await t(guild_id,"promo_gratis"), inline=True)
            conteudo = await t(guild_id,"promo_corre")
        else:
            embed = discord.Embed(title=f"🔥 {nome} - {desconto}% OFF", url=link, color=0x1b2838)
            embed.add_field(name=await t(guild_id,"promo_de"), value=f"~~R$ {preco_original/100:.2f}~~", inline=True)
            embed.add_field(name=await t(guild_id,"promo_por"), value=f"**R$ {preco_final/100:.2f}**", inline=True)
            conteudo = None
        if imagem: embed.set_image(url=imagem)
        embed.set_footer(text="Rogerinho Econômico -- V2.0.0", icon_url=bot.user.display_avatar.url)
        await canal.send(content=conteudo, embed=embed, view=view)
        await asyncio.sleep(0.5)

    async def processar_promos(guild_id, canais_ids):
        try:
            jogos = await buscar_todos_jogos_em_promo()
            print(f"🎮 Steam: {len(jogos)} jogos para guild {guild_id}")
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
                        if canal: await enviar_card_jogo(canal, jogo, guild_id)
                    await database.db_insert("promos", {
                        "id_jogo": id_jogo_str, "guild_id": guild_id,
                        "preco_visto": float(preco_novo_centavos), "nome_jogo": nome_jogo
                    }, upsert=True)
                else:
                    preco_antigo = int(rows[0]["preco_visto"])
                    if preco_novo_centavos < preco_antigo:
                        for cid in canais_ids:
                            canal = bot.get_channel(cid)
                            if canal: await enviar_card_jogo(canal, jogo, guild_id)
                        await database.db_update("promos",
                            {"id_jogo": id_jogo_str, "guild_id": guild_id},
                            {"preco_visto": float(preco_novo_centavos)})
                    elif preco_novo_centavos > preco_antigo:
                        embed_fim = discord.Embed(
                            title=await t(guild_id,"promo_fim_titulo"),
                            description=(await t(guild_id,"promo_fim_desc")).format(
                                nome=nome_jogo, p_ant=f"{preco_antigo/100:.2f}",
                                p_novo=f"{preco_novo_centavos/100:.2f}"),
                            color=0xFF0000)
                        for cid in canais_ids:
                            canal = bot.get_channel(cid)
                            if canal: await canal.send(embed=embed_fim)
                        await database.db_update("promos",
                            {"id_jogo": id_jogo_str, "guild_id": guild_id},
                            {"preco_visto": float(preco_novo_centavos)})
        except Exception as e:
            print(f"❌ Erro processar_promos: {e}")

    @tasks.loop(hours=1)
    async def verificar_promos_pagas(especifico_canal=None):
        if especifico_canal:
            await processar_promos(str(especifico_canal.guild.id), [especifico_canal.id])
        else:
            rows = await database.db_select("config_canais")
            tarefas = []
            for row in rows:
                if row.get("canal_steam"):
                    tarefas.append(processar_promos(row["guild_id"], [row["canal_steam"]]))
        if tarefas:
            await asyncio.gather(*tarefas, return_exceptions=True)

    bot.verificar_promos_pagas       = verificar_promos_pagas
    bot.verificar_jogos_gratis_steam = verificar_promos_pagas
    bot._processar_promos_steam      = processar_promos