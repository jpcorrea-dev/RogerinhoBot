import discord
import aiohttp
import asyncio
from datetime import datetime
from discord.ext import tasks
from discord.ui import View, Button
import database
from i18n import t, obter_idioma
from config import VERSAO
from promocoes.limpeza import limpar_epic_por_lista
from promocoes.config_helpers import resolver_canais_e_cargos
from logs import logar_evento
from rate_limiter import rate_limiter
from utils.visual import cores, MARCA

def registrar_tasks(bot):

    async def processar_epic(guild_id, canais_ids, jogos, cargos_ids=None):
        try:
            for jogo in jogos:
                id_jogo_str  = str(jogo['id'])
                nome_do_jogo = jogo.get("title") or jogo.get("name") or "Jogo Desconhecido"
                promos = jogo.get('promotions')
                if not promos or not promos.get('promotionalOffers'): continue
                ofertas = promos['promotionalOffers'][0]['promotionalOffers']
                is_free = any(
                    o['discountSetting']['discountPercentage'] == 100
                    or o['discountSetting']['discountPercentage'] == 0
                    for o in ofertas
                )
                if not is_free: continue
                
                rows = await database.db_select("promos", {"id_jogo": id_jogo_str, "guild_id": guild_id})
                if rows: continue
                
                slug   = jogo.get('productSlug') or jogo.get('catalogNs',{}).get('mappings',[{}])[0].get('pageSlug')
                link   = f"https://store.epicgames.com/pt-BR/p/{slug}"
                imagem = next((img['url'] for img in jogo['keyImages']
                               if img['type'] in ['OfferImageWide','Thumbnail']), None)
                
                data_fim = None
                try:
                    offer = jogo['promotions']['promotionalOffers'][0]['promotionalOffers'][0]
                    dt    = datetime.fromisoformat(offer['endDate'].replace("Z","+00:00"))
                    idioma = await obter_idioma(guild_id)
                    if idioma == "en":
                        meses = ["January","February","March","April","May","June",
                                 "July","August","September","October","November","December"]
                        data_fim = f"{meses[dt.month-1]} {dt.day}"
                    else:
                        meses = ["janeiro","fevereiro","março","abril","maio","junho",
                                 "julho","agosto","setembro","outubro","novembro","dezembro"]
                        data_fim = f"{dt.day} de {meses[dt.month-1]}"
                except Exception: pass
                
                embed = discord.Embed(title=(await t(guild_id,"epic_jogo_gratis")).format(nome=nome_do_jogo),
                                      url=link, color=cores.SUCESSO)
                # Logo PNG padronizada da Epic Games
                embed.set_thumbnail(url="https://logospng.org/download/epic-games/epic-games-512.png")
                
                embed.add_field(name=await t(guild_id,"promo_por"), value=await t(guild_id,"promo_gratis"), inline=True)
                if data_fim: 
                    embed.add_field(name=await t(guild_id,"epic_ate"), value=f"⏳ {data_fim}", inline=True)
                
                if imagem: embed.set_image(url=imagem)
                embed.set_footer(text=f"{MARCA} • Econômico -- {VERSAO}", icon_url=bot.user.display_avatar.url)
                
                view = View()
                view.add_item(Button(label=await t(guild_id,"botao_epic"), url=link))
                
                for cid in canais_ids:
                    canal = bot.get_channel(cid)
                    if not canal:
                        continue
                    try:
                        mencao = " ".join(f"<@&{cid}>" for cid in (cargos_ids or []) if cid) or None
                        await rate_limiter.acquire()  # garante espaçamento GLOBAL entre servidores
                        await canal.send(content=mencao, embed=embed, view=view)
                    except discord.Forbidden:
                        print(f"⚠️ Epic: sem permissão no canal {cid} (guild {guild_id}) — configure permissões do bot.")
                        await logar_evento(bot, guild_id, "❌ Erro na promoção Epic",
                            f"Sem permissão pra enviar mensagem em <#{cid}>. Verifique as permissões do bot nesse canal.")
                    except Exception as e:
                        print(f"❌ Epic: erro ao enviar no canal {cid}: {e}")
                
                await database.db_insert("promos", {
                    "id_jogo": id_jogo_str, "guild_id": guild_id,
                    "preco_visto": 0.0, "nome_jogo": nome_do_jogo
                }, upsert=True)
        except Exception as e:
            print(f"Erro processar_epic: {e}")

    @tasks.loop(hours=1)
    async def verificar_epic_gratis(especifico_canal=None):
        tarefas = [] # Correção crucial: definida aqui fora
        try:
            url = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=pt-BR&country=BR&allowCountries=BR"
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as r:
                    dados_api = await r.json()
                    jogos = dados_api['data']['Catalog']['searchStore']['elements']

            if not especifico_canal:
                # Remove da tabela `promos` os jogos Epic que já saíram do
                # catálogo grátis atual, pra tabela não crescer toda semana.
                try:
                    removidos = await limpar_epic_por_lista(jogos)
                    if removidos:
                        print(f"🧹 Epic: {removidos} promoções expiradas removidas de 'promos'.")
                except Exception as e:
                    print(f"⚠️ Erro limpeza automática Epic: {e}")

            if especifico_canal:
                gid = str(especifico_canal.guild.id)
                cfg = await database.get_config(gid) or {}
                cargos = cfg.get("cargos_ping_epic") or ([cfg["cargo_ping_epic"]] if cfg.get("cargo_ping_epic") else [])
                tarefas.append(processar_epic(gid, [especifico_canal.id], jogos, cargos_ids=cargos))
            else:
                rows = await database.db_select("config_canais")
                for row in rows:
                    tem_canal = row.get("canal_epic") or row.get("canais_epic")
                    if tem_canal and row.get("epic_ativo", True) != False:
                        canais_ids, cargos_ids, _ = await resolver_canais_e_cargos(row, "epic")
                        if canais_ids:
                            tarefas.append(processar_epic(row["guild_id"], canais_ids, jogos, cargos_ids=cargos_ids))
            if tarefas:
                await asyncio.gather(*tarefas, return_exceptions=True)
        except Exception as e:
            print(f"❌ Erro ao buscar Epic: {e}")

    bot.verificar_epic_gratis = verificar_epic_gratis
    bot._processar_epic       = processar_epic