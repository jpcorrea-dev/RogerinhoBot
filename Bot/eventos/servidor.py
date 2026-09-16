import io
import discord
import aiohttp
import database
from i18n import t
from eventos.boas_vindas_canvas import gerar_boas_vindas_canvas
from promocoes.limpeza import limpar_promos_de_guild
from economia.premium import verificar_premium
from logs import logar_evento
from utils.emojis import reagir
from utils.visual import cores

async def _buscar_avatar(url: str) -> bytes:
    """Baixa o avatar do membro como bytes."""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url) as r:
                if r.status == 200:
                    return await r.read()
    except Exception:
        pass
    return b""

def _preencher_template(template: str, member, guild) -> str:
    return (template
        .replace("{mention}",  member.mention)
        .replace("{nome}",     member.display_name)
        .replace("{servidor}", guild.name)
        .replace("{membros}",  str(guild.member_count)))

def registrar(bot):


    @bot.event
    async def on_guild_join(guild):
        print(f"--- 🚀 NOVO SERVIDOR: {guild.name} ({guild.id}) ---")
        guild_id = str(guild.id)
        for canal in guild.text_channels:
            if canal.permissions_for(guild.me).send_messages:
                embed = discord.Embed(
                    title=await t(guild_id,"join_titulo"),
                    description=await t(guild_id,"join_desc"),
                    color=cores.SUCESSO
                )
                embed.set_footer(text=await t(guild_id,"join_rodape"))
                await canal.send(embed=embed)
                break

    @bot.event
    async def on_guild_remove(guild):
        guild_id = str(guild.id)
        print(f"⚠️ Bot removido do servidor: {guild.name} ({guild_id})", flush=True)
        try:
            removidos = await limpar_promos_de_guild(guild_id)
            if removidos:
                print(f"🧹 {removidos} entradas de 'promos' removidas (guild {guild_id} saiu).")
        except Exception as e:
            print(f"Erro ao limpar promos da guild removida: {e}")

    @bot.event
    async def on_guild_channel_delete(channel):
        guild_id = str(channel.guild.id)
        try:
            config = await database.get_config(guild_id)
            if not config: return
            canal_steam = config.get("canal_steam")
            canal_epic  = config.get("canal_epic")
            if canal_steam and int(channel.id) == int(canal_steam):
                await database.db_update("config_canais",
                    {"guild_id": guild_id}, {"canal_steam": None})
                await database.db_delete("promos", {"guild_id": guild_id})
                print(f"🗑️ Canal Steam removido — guild {channel.guild.id}")
                await logar_evento(bot, guild_id, "⚠️ Canal Steam removido",
                    f"O canal #{channel.name} usado pra promoções Steam foi deletado. Configure um novo no painel.", nivel="aviso")
            if canal_epic and int(channel.id) == int(canal_epic):
                await database.db_update("config_canais",
                    {"guild_id": guild_id}, {"canal_epic": None})
                print(f"🗑️ Canal Epic removido — guild {channel.guild.id}")
                await logar_evento(bot, guild_id, "⚠️ Canal Epic removido",
                    f"O canal #{channel.name} usado pra promoções Epic foi deletado. Configure um novo no painel.", nivel="aviso")
        except Exception as e:
            print(f"Erro ao remover canal: {e}")

    # ── Boas-vindas ───────────────────────────────────────────────────────────

    @bot.event
    async def on_member_join(member):
        guild    = member.guild
        guild_id = str(guild.id)
        try:
            config = await database.get_config(guild_id)
            if not config:
                return

            pro = await verificar_premium(guild_id)

            # ── Cargo(s) automático(s) — Free: 1, Pro: quantos configurar ──────
            cargos_raw = config.get("cargos_boas_vindas") or \
                ([config["cargo_boas_vindas"]] if config.get("cargo_boas_vindas") else [])
            if not pro:
                cargos_raw = cargos_raw[:1]

            cargos_obj = []
            for cid in cargos_raw:
                try:
                    r = guild.get_role(int(cid))
                    if r:
                        cargos_obj.append(r)
                except (TypeError, ValueError):
                    continue

            if cargos_obj:
                try:
                    await member.add_roles(*cargos_obj, reason="Cargo(s) automático(s) de boas-vindas")
                except discord.Forbidden:
                    await logar_evento(bot, guild_id, "❌ Erro ao atribuir cargo de boas-vindas",
                        f"Sem permissão pra atribuir {', '.join(c.mention for c in cargos_obj)} em {member.mention}. "
                        f"Verifique se o cargo do **Rogerinho** está posicionado **acima** desses cargos.")
                except Exception as e:
                    await logar_evento(bot, guild_id, "❌ Erro ao atribuir cargo de boas-vindas",
                        f"Falha ao atribuir cargo(s) em {member.mention}: {e}")

            av_url   = member.display_avatar.replace(size=256, format="png").url
            av_bytes = await _buscar_avatar(av_url)

            # ── Slot 1: mensagem principal (canal_boas_vindas) ──────────────────
            canal_id = config.get("canal_boas_vindas")
            if canal_id:
                canal = guild.get_channel(int(canal_id))
                if canal:
                    try:
                        await _enviar_mensagem_principal(canal, member, guild, config, pro, av_bytes)
                    except discord.Forbidden:
                        await logar_evento(bot, guild_id, "❌ Erro no canal de boas-vindas",
                            f"Sem permissão pra enviar mensagem em {canal.mention}. Verifique as permissões do bot nesse canal.")
                    except Exception as e:
                        await logar_evento(bot, guild_id, "❌ Erro no canal de boas-vindas",
                            f"Falha ao enviar mensagem em {canal.mention}: {e}")
                else:
                    await logar_evento(bot, guild_id, "⚠️ Canal de boas-vindas não encontrado",
                        "O canal configurado pra boas-vindas não existe mais (foi deletado?). Configure um novo no painel.", nivel="aviso")

            # ── Slot 2 (Pro): mensagem simples extra em outro canal ─────────────
            if pro:
                canal_geral_id = config.get("canal_geral_boas_vindas")
                if canal_geral_id:
                    canal_geral = guild.get_channel(int(canal_geral_id))
                    if canal_geral:
                        msg_geral = _preencher_template(
                            config.get("msg_geral_boas_vindas") or "👋 Bem-vindo(a), {mention}!", member, guild)
                        try:
                            await canal_geral.send(content=msg_geral)
                        except discord.Forbidden:
                            await logar_evento(bot, guild_id, "❌ Erro na mensagem extra de boas-vindas",
                                f"Sem permissão pra enviar mensagem em {canal_geral.mention}.")
                        except Exception as e:
                            await logar_evento(bot, guild_id, "❌ Erro na mensagem extra de boas-vindas",
                                f"Falha ao enviar mensagem em {canal_geral.mention}: {e}")
                    else:
                        await logar_evento(bot, guild_id, "⚠️ Canal extra de boas-vindas não encontrado",
                            "O canal extra configurado (mensagem simples) não existe mais.", nivel="aviso")

                # ── Slot 3 (Pro): DM pro membro ──────────────────────────────────
                if config.get("dm_boas_vindas_ativo"):
                    msg_dm = _preencher_template(
                        config.get("msg_dm_boas_vindas") or "👋 Bem-vindo(a) ao **{servidor}**, {nome}!", member, guild)
                    try:
                        await member.send(msg_dm)
                    except discord.Forbidden:
                        pass  # PV fechado é muito comum — não é um erro que o admin precisa ver
                    except Exception as e:
                        await logar_evento(bot, guild_id, "⚠️ Erro ao enviar DM de boas-vindas",
                            f"Falha inesperada ao mandar DM pra {member.mention}: {e}", nivel="aviso")

        except Exception as e:
            print(f"[JOIN] Erro no on_member_join: {e}")
            await logar_evento(bot, guild_id, "❌ Erro geral no boas-vindas", str(e))

    async def _enviar_mensagem_principal(canal, member, guild, config, pro, av_bytes):
        """Monta e envia a mensagem/canvas principal de boas-vindas no canal configurado."""
        msg = _preencher_template(config.get("msg_boasvindas") or "👋 Bem-vindo(a) {mention}!", member, guild)
        modo    = config.get("modo_boasvindas") or "embed"
        cor_hex = config.get("cor_embed_boasvindas") or "#9D4EDD"
        try:
            cor_int = int(cor_hex.lstrip("#"), 16)
        except Exception:
            cor_int = cores.PRIMARIA

        fundo_url = config.get("fundo_boasvindas") or None

        if modo == "somente_texto":
            msg_bv = await canal.send(content=msg)
            await reagir(msg_bv, "festa", fallback="🎉")
            return

        # Customização visual do canvas — exclusiva Pro
        layout       = config.get("layout_boasvindas")       if pro else None
        fonte_titulo = config.get("fonte_titulo_boasvindas") if pro else None
        cor_titulo   = config.get("cor_titulo_boasvindas")   if pro else None

        buf, ext = await gerar_boas_vindas_canvas(
            nome          = member.display_name,
            avatar_bytes  = av_bytes,
            nome_servidor = guild.name,
            total_membros = guild.member_count,
            entrada       = True,
            fundo_url     = fundo_url,
            layout        = layout,
            fonte_titulo  = fonte_titulo,
            cor_titulo    = cor_titulo,
        )
        nome_arquivo = f"boas_vindas.{ext}"

        if modo == "simples":
            msg_bv = await canal.send(content=msg, file=discord.File(fp=buf, filename=nome_arquivo))
            await reagir(msg_bv, "festa", fallback="🎉")
        else:
            arquivo = discord.File(fp=buf, filename=nome_arquivo)
            embed   = discord.Embed(description=msg, color=cor_int)
            embed.set_image(url=f"attachment://{nome_arquivo}")
            msg_bv  = await canal.send(embed=embed, file=arquivo)
            await reagir(msg_bv, "festa", fallback="🎉")

    # ── Saída ─────────────────────────────────────────────────────────────────

    @bot.event
    async def on_member_remove(member):
        guild    = member.guild
        guild_id = str(guild.id)
        try:
            config = await database.get_config(guild_id)
            if not config:
                return

            # Respeita o toggle de saída
            if not config.get("saida_ativo"):
                return

            # Usa canal_saida se configurado, senão cai no canal_boas_vindas
            canal_id = config.get("canal_saida") or config.get("canal_boas_vindas")
            if not canal_id:
                return

            canal = guild.get_channel(int(canal_id))
            if not canal:
                await logar_evento(bot, guild_id, "⚠️ Canal de saída não encontrado",
                    "O canal configurado pra mensagem de saída não existe mais (foi deletado?). Configure um novo no painel.", nivel="aviso")
                return

            pro = await verificar_premium(guild_id)
            av_url    = member.display_avatar.replace(size=256, format="png").url
            av_bytes  = await _buscar_avatar(av_url)
            fundo_url = config.get("fundo_saida") or None

            layout       = config.get("layout_saida")       if pro else None
            fonte_titulo = config.get("fonte_titulo_saida") if pro else None
            cor_titulo   = config.get("cor_titulo_saida")   if pro else None

            buf, ext = await gerar_boas_vindas_canvas(
                nome          = member.display_name,
                avatar_bytes  = av_bytes,
                nome_servidor = guild.name,
                total_membros = guild.member_count,
                entrada       = False,
                fundo_url     = fundo_url,
                layout        = layout,
                fonte_titulo  = fonte_titulo,
                cor_titulo    = cor_titulo,
            )

            msg_template = config.get("msg_saida") or "👋 **{nome}** saiu do servidor."
            msg = (msg_template
                   .replace("{nome}",     member.display_name)
                   .replace("{servidor}", guild.name)
                   .replace("{membros}",  str(guild.member_count)))

            try:
                await canal.send(
                    content = msg,
                    file    = discord.File(fp=buf, filename=f"saida.{ext}")
                )
            except discord.Forbidden:
                await logar_evento(bot, guild_id, "❌ Erro no canal de saída",
                    f"Sem permissão pra enviar mensagem em {canal.mention}. Verifique as permissões do bot nesse canal.")

        except Exception as e:
            print(f"[LEAVE] Erro no on_member_remove: {e}")
            await logar_evento(bot, guild_id, "❌ Erro geral na mensagem de saída", str(e))
