import io
import discord
import aiohttp
import database
from i18n import t
from eventos.boas_vindas_canvas import gerar_boas_vindas_canvas
from promocoes.limpeza import limpar_promos_de_guild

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
                    color=0x00FF00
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
        try:
            config = await database.get_config(str(channel.guild.id))
            if not config: return
            canal_steam = config.get("canal_steam")
            canal_epic  = config.get("canal_epic")
            if canal_steam and int(channel.id) == int(canal_steam):
                await database.db_update("config_canais",
                    {"guild_id": str(channel.guild.id)}, {"canal_steam": None})
                await database.db_delete("promos", {"guild_id": str(channel.guild.id)})
                print(f"🗑️ Canal Steam removido — guild {channel.guild.id}")
            if canal_epic and int(channel.id) == int(canal_epic):
                await database.db_update("config_canais",
                    {"guild_id": str(channel.guild.id)}, {"canal_epic": None})
                print(f"🗑️ Canal Epic removido — guild {channel.guild.id}")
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

            # Cargo automático
            cargo_id = config.get("cargo_boas_vindas")
            if cargo_id:
                try:
                    cargo = guild.get_role(int(cargo_id))
                    if cargo:
                        await member.add_roles(cargo, reason="Cargo automático de boas-vindas")
                except Exception as e:
                    print(f"[JOIN] Erro ao atribuir cargo: {e}")

            # Canvas
            canal_id = config.get("canal_boas_vindas")
            if not canal_id:
                return

            canal = guild.get_channel(int(canal_id))
            if not canal:
                return

            av_url    = member.display_avatar.replace(size=256, format="png").url
            av_bytes  = await _buscar_avatar(av_url)

            # Mensagem customizada
            msg_template = config.get("msg_boasvindas") or "👋 Bem-vindo(a) {mention}!"
            msg = msg_template \
                .replace("{mention}", member.mention) \
                .replace("{nome}",    member.display_name) \
                .replace("{servidor}", guild.name) \
                .replace("{membros}", str(guild.member_count))

            modo = config.get("modo_boasvindas") or "embed"
            cor_hex = config.get("cor_embed_boasvindas") or "#5865F2"

            # Converte hex para int (Discord embed color)
            try:
                cor_int = int(cor_hex.lstrip("#"), 16)
            except Exception:
                cor_int = 0x5865F2

            fundo_url = config.get("fundo_boasvindas") or None

            if modo == "somente_texto":
                await canal.send(content=msg)

            elif modo == "simples":
                buf = await gerar_boas_vindas_canvas(
                    nome          = member.display_name,
                    avatar_bytes  = av_bytes,
                    nome_servidor = guild.name,
                    total_membros = guild.member_count,
                    entrada       = True,
                    fundo_url     = fundo_url,
                )
                await canal.send(
                    content = msg,
                    file    = discord.File(fp=buf, filename="boas_vindas.png")
                )

            else:
                buf = await gerar_boas_vindas_canvas(
                    nome          = member.display_name,
                    avatar_bytes  = av_bytes,
                    nome_servidor = guild.name,
                    total_membros = guild.member_count,
                    entrada       = True,
                    fundo_url     = fundo_url,
                )
                arquivo = discord.File(fp=buf, filename="boas_vindas.png")
                embed   = discord.Embed(description=msg, color=cor_int)
                embed.set_image(url="attachment://boas_vindas.png")
                await canal.send(embed=embed, file=arquivo)

        except Exception as e:
            print(f"[JOIN] Erro no on_member_join: {e}")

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
                return

            av_url    = member.display_avatar.replace(size=256, format="png").url
            av_bytes  = await _buscar_avatar(av_url)
            fundo_url = config.get("fundo_saida") or None

            buf = await gerar_boas_vindas_canvas(
                nome          = member.display_name,
                avatar_bytes  = av_bytes,
                nome_servidor = guild.name,
                total_membros = guild.member_count,
                entrada       = False,
                fundo_url     = fundo_url,
            )

            msg_template = config.get("msg_saida") or "👋 **{nome}** saiu do servidor."
            msg = (msg_template
                   .replace("{nome}",     member.display_name)
                   .replace("{servidor}", guild.name)
                   .replace("{membros}",  str(guild.member_count)))

            await canal.send(
                content = msg,
                file    = discord.File(fp=buf, filename="saida.png")
            )

        except Exception as e:
            print(f"[LEAVE] Erro no on_member_remove: {e}")
