import discord
import database
from i18n import t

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
