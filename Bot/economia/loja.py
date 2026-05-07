import discord
import time
from PIL import Image
import os
from discord.ext import commands
from discord import app_commands
from discord.ui import View, Button
import database
from i18n import t
from economia.moedas import get_ou_criar_carteira
from economia.loja_canvas import gerar_loja_canvas, carregar_skins_essenciais
from comandos.skin_loja import get_skin_ativa

NOME_MAX_CHARS = 25
SLOTS_POR_PAGINA = 6

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SKINS_CACHE = {}

def carregar_skins_essenciais():
    skins_para_cache = [
        "loja-pt.png",
        "loja-pt-CatKawaii.png",
        "loja-pt-Cyberpunk.png",
        "loja-pt-Praia.png",
        "loja-pt-Gotico.png",
        "loja-pt-Arcade.png",
        "loja-en.png",
        "loja-en-CatKawaii.png",
        "loja-en-Cyberpunk.png",
        "loja-en-Praia.png",
        "loja-en-Gotico.png",
        "loja-en-Arcade.png"
    ]
    
    for nome_arquivo in skins_para_cache:
        # 2. Identifica a pasta correta
        pasta = "loja-pt-skin" if "pt" in nome_arquivo else "loja-en-skin"
        
        # 3. Monta o caminho completo usando a BASE_DIR que definimos acima
        caminho = os.path.join(BASE_DIR, "img", pasta, nome_arquivo)
        
        if os.path.exists(caminho):
            try:
                SKINS_CACHE[nome_arquivo] = Image.open(caminho).convert("RGBA")
                print(f"✅ Skin cacheada: {nome_arquivo}")
            except Exception as e:
                print(f"❌ Erro ao abrir {nome_arquivo}: {e}")
        else:
            print(f"⚠️ Arquivo não encontrado: {caminho}")

async def autocomplete_itens(interaction: discord.Interaction, current: str):
    try:
        guild_id = str(interaction.guild_id)
        itens = await database.db_select("loja", {"guild_id": guild_id})
        if not itens:
            return []
        return [
            app_commands.Choice(name=item["nome"][:NOME_MAX_CHARS], value=str(item["id"]))
            for item in itens
            if current.lower() in item["nome"].lower()
        ][:25]
    except Exception as e:
        print(f"❌ Erro autocomplete loja: {e}")
        return []

class ModalAnuncio(discord.ui.Modal, title="📢 Enviar Anúncio"):
    texto = discord.ui.TextInput(
        label="Mensagem do Anúncio",
        style=discord.TextStyle.paragraph,
        placeholder="O que você quer anunciar para o servidor?",
        required=True,
        max_length=500
    )

    def __init__(self, canal_id, bot):
        super().__init__()
        self.canal_id = canal_id
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        canal = self.bot.get_channel(int(self.canal_id))
        if canal:
            embed = discord.Embed(
                title="📢 ANÚNCIO",
                description=self.texto.value,
                color=discord.Color.gold()
            )
            embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
            await canal.send(embed=embed)
            await interaction.response.send_message("✅ Anúncio enviado!", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Canal não encontrado.", ephemeral=True)

def registrar(bot):
    loja_group = app_commands.Group(name="set-loja", description="Gerencia a loja do servidor")

    @loja_group.command(name="adicionar", description="Adiciona um item à loja")
    @app_commands.describe(
        nome="Nome do item (máx 25 caracteres)",
        tipo="Tipo do item",
        preco="Preço em Roger Coins",
        duracao_h="Duração em horas (0 = permanente)",
        descricao="Descrição curta do item",
        multiplicador="Apenas para Boost: quantas vezes multiplica (ex: 2, 3, 5)",
        boost_alvo="Apenas para Boost: o que será multiplicado",
        cor_boost="Apenas para Boost: cor do ícone na loja",
        cargo="Apenas para tipo Cargo: selecione o cargo aqui",
        canal="Apenas para Anúncio: canal onde a mensagem será enviada",
    )
    @app_commands.choices(
        tipo=[
            app_commands.Choice(name="🎭 Cargo", value="cargo"),
            app_commands.Choice(name="🎖️ Título no perfil", value="titulo"),
            app_commands.Choice(name="⚡ Boost", value="boost"),
            app_commands.Choice(name="📢 Anúncio", value="anuncio"),
        ],
        boost_alvo=[
            app_commands.Choice(name="Coins e Pontos", value="ambos"),
            app_commands.Choice(name="Somente Coins",  value="coins"),
            app_commands.Choice(name="Somente Pontos", value="pontos"),
        ],
        cor_boost=[
            app_commands.Choice(name="Roxo", value="roxo"),
            app_commands.Choice(name="Azul", value="azul"),
            app_commands.Choice(name="Verde", value="verde"),
            app_commands.Choice(name="Vermelho", value="vermelho"),
            app_commands.Choice(name="Amarelo", value="amarelo"),
            app_commands.Choice(name="MultiCor", value="multi"),
            app_commands.Choice(name="Preto", value="preto"),
        ]
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_adicionar(
        interaction: discord.Interaction,
        nome: str,
        tipo: app_commands.Choice[str],
        preco: int,
        duracao_h: int = 0,
        descricao: str = "",
        multiplicador: int = 2,
        boost_alvo: app_commands.Choice[str] = None,
        cor_boost: app_commands.Choice[str] = None,
        cargo: discord.Role = None,
        canal: discord.TextChannel = None
    ):
        guild_id = str(interaction.guild_id)

        if len(nome) > NOME_MAX_CHARS:
            await interaction.response.send_message(
                f"❌ Nome muito longo! Máximo de {NOME_MAX_CHARS} caracteres.", ephemeral=True
            )
            return

        if preco <= 0:
            await interaction.response.send_message("❌ O preço deve ser maior que 0.", ephemeral=True)
            return

        if multiplicador < 2 or multiplicador > 10:
            await interaction.response.send_message("❌ Multiplicador deve ser entre 2 e 10.", ephemeral=True)
            return

        valor = ""
        if tipo.value == "cargo":
            if cargo:
                valor = str(cargo.id)
            else:
                await interaction.response.send_message(
                    "❌ Para tipo **cargo**, selecione um cargo no parâmetro `cargo`.", ephemeral=True
                )
                return

        elif tipo.value == "boost":
            alvo  = boost_alvo.value if boost_alvo else "ambos"
            cor   = cor_boost.value if cor_boost else "roxo"
            valor = f"{multiplicador}x_{alvo};{cor}"
            if not descricao:
                descricao = f"Boost {multiplicador}x {alvo}"

        elif tipo.value == "anuncio":
            if not canal:
                return await interaction.response.send_message("❌ Escolha um canal!", ephemeral=True)
            valor = str(canal.id)
            if not descricao:
                descricao = f"Envia um anúncio em #{canal.name}"

        await database.db_insert("loja", {
            "guild_id":  guild_id,
            "nome":      nome[:NOME_MAX_CHARS],
            "descricao": descricao[:50] if descricao else f"Tipo: {tipo.name}",
            "preco":     preco,
            "tipo":      tipo.value,
            "valor":     valor,
            "duracao_h": duracao_h if duracao_h > 0 else None
        })

        duracao_txt = f"{duracao_h}h" if duracao_h > 0 else "permanente"
        await interaction.response.send_message(
            f"✅ Item **{nome}** adicionado!\n"
            f"Tipo: `{tipo.name}` | Preço: **{preco} RC** | Duração: `{duracao_txt}`",
            ephemeral=True
        )

    @loja_group.command(name="remover", description="Remove um item da loja")
    @app_commands.describe(item="Item a remover")
    @app_commands.autocomplete(item=autocomplete_itens)
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_remover(interaction: discord.Interaction, item: str):
        guild_id = str(interaction.guild_id)

        rows = await database.db_select("loja", {"id": item, "guild_id": guild_id})
        if not rows:
            await interaction.response.send_message("❌ Item não encontrado.", ephemeral=True)
            return

        nome_item = rows[0]["nome"]
        await database.db_delete("loja", {"id": item, "guild_id": guild_id})
        await interaction.response.send_message(
            f"🗑️ Item **{nome_item}** removido da loja!", ephemeral=True
        )

    @loja_group.command(name="listar", description="Lista todos os itens cadastrados na loja")
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_listar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        itens = await database.db_select("loja", {"guild_id": guild_id})

        if not itens:
            await interaction.response.send_message("A loja está vazia.", ephemeral=True)
            return

        embed = discord.Embed(title="📋 Itens da Loja", color=0xF1C40F)
        for item in itens:
            duracao = f"{item['duracao_h']}h" if item.get("duracao_h") else "permanente"
            embed.add_field(
                name=f"[{item['id']}] {item['nome']}",
                value=f"Tipo: `{item['tipo']}` | Preço: **{item['preco']} 🪙** | Duração: `{duracao}`\n_{item.get('descricao','')}_",
                inline=False
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    bot.tree.add_command(loja_group)

    @bot.command(name="loja")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def loja(ctx):
        guild_id = str(ctx.guild.id)
        
        # 1. Busca configurações básicas uma única vez
        config = await database.get_config(guild_id)
        idioma = config.get("idioma", "pt") if config else "pt"
        itens  = await database.db_select("loja", {"guild_id": guild_id})

        if not itens:
            await ctx.send(await t(guild_id, "loja_vazia"))
            return

        # 2. Prepara a paginação
        total_paginas = max(1, -(-len(itens) // SLOTS_POR_PAGINA))
        pagina_atual  = [0] # Usamos lista para ser mutável dentro da View

        # 3. Busca as skins ativas do servidor uma única vez aqui
        skin_pt, skin_en = await get_skin_ativa(guild_id)

        async def enviar_pagina(ctx_or_interaction, pagina):
            """Função interna para gerar e enviar/editar a imagem da loja."""
            # Geramos a imagem (o canvas já usa o cache se existir)[cite: 6]
            buffer = await gerar_loja_canvas(itens, pagina, total_paginas, idioma, skin_pt, skin_en)
            
            arquivo = discord.File(fp=buffer, filename="loja.jpg")
            itens_pagina = itens[pagina * SLOTS_POR_PAGINA:(pagina + 1) * SLOTS_POR_PAGINA]
            
            # Criamos a View com os botões de compra e navegação
            view = LojaView(itens_pagina, itens, guild_id, pagina, total_paginas, pagina_atual, bot, enviar_pagina)

            if isinstance(ctx_or_interaction, discord.Interaction):
                # Se veio de um botão, editamos a mensagem original
                await ctx_or_interaction.edit_original_response(attachments=[arquivo], view=view)
            else:
                # Se veio do comando !loja, enviamos uma nova mensagem
                await ctx_or_interaction.send(file=arquivo, view=view)

        # 4. Chama a função pela primeira vez para abrir a página 0
        await enviar_pagina(ctx, 0)

    @loja.error
    async def loja_error(ctx, error):
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"⚠️ **Calma lá!** O Rogerinho está processando muitos itens. Tente novamente em {error.retry_after:.1f}s.", delete_after=5)


class BotaoComprar(Button):
    def __init__(self, item: dict, guild_id: str, bot, row: int = 0):
        super().__init__(
            label=f"🛒 {item['nome'][:20]}",
            style=discord.ButtonStyle.success,
            custom_id=f"comprar_{item['id']}",
            row=row
        )
        self.item     = item
        self.guild_id = guild_id
        self.bot      = bot

    async def callback(self, interaction: discord.Interaction):
        user_id  = str(interaction.user.id)
        guild_id = self.guild_id
        item     = self.item

        carteira = await get_ou_criar_carteira(user_id, guild_id)
        coins    = carteira.get("coins", 0)

        if coins < item["preco"]:
            await interaction.response.send_message(
                (await t(guild_id, "loja_sem_coins")).format(preco=item["preco"]),
                ephemeral=True
            )
            return

        await database.db_update("carteira",
            {"user_id": user_id, "guild_id": guild_id},
            {"coins": coins - item["preco"]}
        )

        tipo       = item["tipo"]
        valor_item = item.get("valor") or ""

        if tipo == "titulo":
            await database.db_update("carteira",
                {"user_id": user_id, "guild_id": guild_id},
                {"titulo": item["nome"]}
            )

        elif tipo == "boost":
            duracao_h   = item.get("duracao_h") or 24
            expira      = int(time.time()) + duracao_h * 3600
            valor_bruto = valor_item or "2x_ambos;roxo"
            valor_boost = valor_bruto.split(";")[0]
            await database.db_update("carteira",
                {"user_id": user_id, "guild_id": guild_id},
                {"boost_expira": expira, "boost_valor": valor_boost}
            )


        elif tipo == "cargo":
            if valor_item:
                try:
                    cargo_id = int(valor_item)
                    cargo    = interaction.guild.get_role(cargo_id)
                    if cargo:
                        await interaction.user.add_roles(cargo, reason="Compra na loja Rogerinho")
                        if item.get("duracao_h"):
                            expira = int(time.time()) + item["duracao_h"] * 3600
                            await database.db_insert("itens_ativos", {
                                "user_id":   user_id,
                                "guild_id":  guild_id,
                                "tipo":      "cargo",
                                "valor":     valor_item,
                                "expira_em": expira
                            })
                    else:
                        await interaction.response.send_message(
                            "⚠️ Cargo não encontrado no servidor. Contate um admin.", ephemeral=True
                        )
                except Exception as e:
                    print(f"❌ Erro ao dar cargo: {e}")
            else:
                await interaction.response.send_message(
                    "⚠️ Este cargo não está configurado. Readicione o item com /set-loja adicionar.", ephemeral=True
                )

        elif tipo == "anuncio":
            await interaction.response.send_modal(ModalAnuncio(valor_item, self.bot))
            return

        await interaction.response.send_message(
            (await t(guild_id, "loja_compra_ok")).format(item=item["nome"]),
            ephemeral=True
        )


class BotaoNavegar(Button):
    def __init__(self, label: str, direcao: int, pagina_atual: list,
                 total_paginas: int, disabled: bool, enviar_pagina, row: int = 1):
        super().__init__(
            label=label,
            style=discord.ButtonStyle.secondary,
            disabled=disabled,
            row=row
        )
        self.direcao       = direcao
        self.pagina_atual  = pagina_atual
        self.total_paginas = total_paginas
        self.enviar_pagina = enviar_pagina

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer() 
        
        self.pagina_atual[0] += self.direcao
        await self.enviar_pagina(interaction, self.pagina_atual[0])


class LojaView(View):
    def __init__(self, itens_pagina, todos_itens, guild_id, pagina,
                 total_paginas, pagina_atual, bot, enviar_pagina):
        super().__init__(timeout=120)

        for item in itens_pagina[:5]:
            self.add_item(BotaoComprar(item, guild_id, bot, row=0))

        if len(itens_pagina) > 5:
            self.add_item(BotaoComprar(itens_pagina[5], guild_id, bot, row=1))

        if total_paginas > 1:
            self.add_item(BotaoNavegar(
                "◀", -1, pagina_atual, total_paginas,
                disabled=(pagina == 0), enviar_pagina=enviar_pagina, row=1
            ))
            self.add_item(BotaoNavegar(
                "▶", +1, pagina_atual, total_paginas,
                disabled=(pagina >= total_paginas - 1), enviar_pagina=enviar_pagina, row=1
            ))

