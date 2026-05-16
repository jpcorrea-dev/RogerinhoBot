import discord
import time
import os
import aiohttp
from discord.ext import commands
from discord import app_commands
from discord.ui import View, Button
import database
from i18n import t
from economia.moedas import get_ou_criar_carteira
from economia.loja_canvas import gerar_loja_canvas, carregar_skins_essenciais
from comandos.skin_loja import get_skin_ativa

# Canal privado dedicado ao cache de imagens da loja
ID_CANAL_CACHE   = 1504867728635461713

NOME_MAX_CHARS   = 25
SLOTS_POR_PAGINA = 6

# FIX: Removidas as definições duplicadas de SKINS_CACHE e carregar_skins_essenciais
# que existiam aqui antes e conflitavam com loja_canvas.py (dois dicts separados em memória)

async def invalidar_cache_loja(guild_id: str):
    """Remove os links de cache quando a loja é alterada pelo ADM."""
    try:
        await database.db_delete("cache_loja", {"guild_id": str(guild_id)})
        print(f"[CACHE] Cache invalidado para o servidor {guild_id}")
    except Exception as e:
        print(f"❌ Erro ao invalidar cache: {e}")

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

    def __init__(self, canal_id, bot, user_id, guild_id, item):
        super().__init__()
        self.canal_id = canal_id
        self.bot      = bot
        # FIX: guardamos os dados para debitar APENAS após o anúncio ser enviado
        self.user_id  = user_id
        self.guild_id = guild_id
        self.item     = item

    async def on_submit(self, interaction: discord.Interaction):
        try:
            canal = self.bot.get_channel(int(self.canal_id))
            if not canal:
                canal = await self.bot.fetch_channel(int(self.canal_id))

            if not canal:
                await interaction.response.send_message(
                    "❌ Canal não encontrado. Sua compra não foi debitada.", ephemeral=True
                )
                return

            embed = discord.Embed(
                title="📢 ANÚNCIO",
                description=self.texto.value,
                color=discord.Color.gold()
            )
            embed.set_author(
                name=interaction.user.display_name,
                icon_url=interaction.user.display_avatar.url
            )
            await canal.send(embed=embed)

            # FIX: débito só acontece DEPOIS que o anúncio foi enviado com sucesso
            carteira = await get_ou_criar_carteira(self.user_id, self.guild_id)
            coins    = carteira.get("coins", 0)
            await database.db_update(
                "carteira",
                {"user_id": self.user_id, "guild_id": self.guild_id},
                {"coins": coins - self.item["preco"]}
            )
            await interaction.response.send_message(
                f"✅ Anúncio enviado e compra de **{self.item['nome']}** realizada!",
                ephemeral=True
            )
        except Exception as e:
            print(f"❌ Erro ao enviar anúncio: {e}")
            await interaction.response.send_message(
                "❌ Ocorreu um erro ao enviar o anúncio. Sua compra não foi debitada.",
                ephemeral=True
            )


def registrar(bot):
    loja_group = app_commands.Group(name="loja", description="Gerencia a loja do servidor")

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
            app_commands.Choice(name="🎭 Cargo",            value="cargo"),
            app_commands.Choice(name="🎖️ Título no perfil", value="titulo"),
            app_commands.Choice(name="⚡ Boost",            value="boost"),
            app_commands.Choice(name="📢 Anúncio",          value="anuncio"),
        ],
        boost_alvo=[
            app_commands.Choice(name="Coins e Pontos", value="ambos"),
            app_commands.Choice(name="Somente Coins",  value="coins"),
            app_commands.Choice(name="Somente Pontos", value="pontos"),
        ],
        cor_boost=[
            app_commands.Choice(name="Roxo",     value="roxo"),
            app_commands.Choice(name="Azul",     value="azul"),
            app_commands.Choice(name="Verde",    value="verde"),
            app_commands.Choice(name="Vermelho", value="vermelho"),
            app_commands.Choice(name="Amarelo",  value="amarelo"),
            app_commands.Choice(name="MultiCor", value="multi"),
            app_commands.Choice(name="Preto",    value="preto"),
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
            if not cargo:
                return await interaction.response.send_message(
                    "❌ Para tipo **cargo**, selecione um cargo no parâmetro `cargo`.", ephemeral=True
                )
            valor = str(cargo.id)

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
        await invalidar_cache_loja(guild_id)
        await interaction.response.send_message(
            f"✅ Item **{nome}** adicionado!\n"
            f"Tipo: `{tipo.name}` | Preço: **{preco} RC** | Duração: `{duracao_txt}`",
            ephemeral=True
        )

    @loja_group.command(name="remover", description="Remove um item da loja")
    @app_commands.describe(item="Selecione o item para remover")
    @app_commands.autocomplete(item=autocomplete_itens)
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_remover(interaction: discord.Interaction, item: str):
        guild_id = str(interaction.guild_id)
        try:
            item_id = int(item)
            res = await database.db_delete("loja", {"id": item_id, "guild_id": guild_id})
            if res:
                await invalidar_cache_loja(guild_id)
                await interaction.response.send_message("🗑️ Item removido com sucesso!", ephemeral=True)
            else:
                await interaction.response.send_message("❌ Item não encontrado.", ephemeral=True)
        except ValueError:
            await interaction.response.send_message("❌ Selecione um item válido da lista.", ephemeral=True)

    @loja_group.command(name="listar", description="Lista todos os itens cadastrados na loja")
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_listar(interaction: discord.Interaction):
        guild_id = str(interaction.guild_id)
        itens = await database.db_select("loja", {"guild_id": guild_id})

        if not itens:
            await interaction.response.send_message(
                "❌ A loja está vazia.",
                ephemeral=True
            )
            return

        TIPO_INFO = {
            "cargo":   {"emoji": "🎭", "nome": "Cargos"},
            "titulo":  {"emoji": "🎖️", "nome": "Títulos"},
            "boost":   {"emoji": "⚡", "nome": "Boosts"},
            "anuncio": {"emoji": "📢", "nome": "Anúncios"},
        }

        grupos = {}

        for item in itens:
            grupos.setdefault(item["tipo"], []).append(item)

        embed = discord.Embed(
            title="🏪 Loja Premium",
            description=(
                f"> Sistema de itens do servidor\n"
                f"> `{len(itens)} itens disponíveis`"
            ),
            color=0xF1C40F
        )

        if interaction.guild.icon:
           embed.set_thumbnail(url=interaction.guild.icon.url)

        for tipo, lista in grupos.items():
            info = TIPO_INFO.get(tipo, {"emoji": "📦", "nome": tipo.capitalize()})

            texto = ""

            for item in lista:
                preco = f"{item['preco']:,}".replace(",", ".")
                duracao = f"{item['duracao_h']}h" if item.get("duracao_h") else "Permanente"

                texto += (
                   f"╭ {info['emoji']} **{item['nome']}**\n"
                   f"╰ 💰 `{preco} RC` • ⏳ `{duracao}`\n"
                )

                desc = item.get("descricao")

                if desc:
                    texto += f"┊ {desc}\n"

                texto += "\n"

            embed.add_field(
                name=f"╭・{info['nome']}",
                value=texto,
                inline=False
            )

        embed.set_footer(
            text=f"{interaction.guild.name} • Sistema de Loja",
            icon_url=interaction.guild.icon.url if interaction.guild.icon else None
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )


    bot.tree.add_command(loja_group)

    # ── Comando principal da loja ─────────────────────────────────────────────

    @bot.command(name="loja")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def loja(ctx):
        guild_id = str(ctx.guild.id)

        config = await database.get_config(guild_id)
        idioma = config.get("idioma", "pt") if config else "pt"
        itens  = await database.db_select("loja", {"guild_id": guild_id})

        if not itens:
            await ctx.send(await t(guild_id, "loja_vazia"))
            return

        total_paginas = max(1, -(-len(itens) // SLOTS_POR_PAGINA))
        pagina_atual  = [0]
        skin_pt, skin_en = await get_skin_ativa(guild_id)

        async def enviar_pagina(ctx_or_interaction, pagina: int):
            """Gera (ou usa cache) e envia/edita a imagem da loja."""

            skin_ativa = skin_pt if idioma == "pt" else skin_en
            url_imagem = None

            # Tenta usar o cache do banco
            cache = await database.db_select("cache_loja", {
                "guild_id":   guild_id,
                "pagina":     pagina,
                "skin_ativa": skin_ativa
            })

            if cache:
                url_candidata = cache[0]["url_anexo"]

                # Verifica se a URL ainda está válida
                try:
                    async with aiohttp.ClientSession() as session:
                        async with session.head(
                            url_candidata,
                            timeout=aiohttp.ClientTimeout(total=3)
                        ) as resp:

                            if resp.status == 200:
                                url_imagem = url_candidata
                            else:
                                print(f"[CACHE] URL expirada para {guild_id} p{pagina}, regenerando...")
                                await invalidar_cache_loja(guild_id)

                except Exception:
                    await invalidar_cache_loja(guild_id)

            # Se não tiver cache válido
            if not url_imagem:

                embed_loading = discord.Embed(
                    title="🏪 Carregando Loja...",
                    description=(
                        "ㅤ\n"
                        "🐱 **Os gatinhos do Rogerinho estão organizando os produtos...**\n\n"
                        "ㅤ  `A primeira geração pode levar alguns segundos ☕`\n"
                        "ㅤ"
                    ),
                    color=0xF1C40F
                )

                embed_loading.set_image(
                    url="https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExcjR4bzJhNHo2ZWR3dDZteWNndThramR4MXF1NWVycnB0dXNiY2JlNCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/LHZyixOnHwDDy/giphy.gif"
                )

                msg_loading = await ctx.send(embed=embed_loading)

                # Gera canvas
                buffer = await gerar_loja_canvas(
                    itens,
                    pagina,
                    total_paginas,
                    idioma,
                    skin_pt,
                    skin_en
                )

                # Busca canal de cache
                canal_cache = bot.get_channel(ID_CANAL_CACHE)

                if not canal_cache:
                    canal_cache = await bot.fetch_channel(ID_CANAL_CACHE)

                # Envia imagem para o canal de cache
                file = discord.File(
                    fp=buffer,
                    filename=f"loja_{guild_id}_{pagina}.png"
                )

                msg_c = await canal_cache.send(
                    content=f"Cache: {guild_id}",
                    file=file
                )

                url_imagem = msg_c.attachments[0].url

                # Salva no banco
                await database.db_insert("cache_loja", {
                    "guild_id":   guild_id,
                    "pagina":     pagina,
                    "skin_ativa": skin_ativa,
                    "url_anexo":  url_imagem
                })

                # Remove loading
                await msg_loading.delete()

            itens_pg = itens[
                pagina * SLOTS_POR_PAGINA:
                (pagina + 1) * SLOTS_POR_PAGINA
            ]

            view = LojaView(
                itens_pg,
                itens,
                guild_id,
                pagina,
                total_paginas,
                pagina_atual,
                bot,
                enviar_pagina
            )

            if isinstance(ctx_or_interaction, discord.Interaction):

                await ctx_or_interaction.edit_original_response(
                    content=url_imagem,
                    view=view
                )

            else:

                await ctx_or_interaction.send(
                    content=url_imagem,
                    view=view
                )

        await enviar_pagina(ctx, 0)


    @loja.error
    async def loja_error(ctx, error):

        if isinstance(error, commands.CommandOnCooldown):

            await ctx.send(
                f"⚠️ **Calma lá!** Tente novamente em {error.retry_after:.1f}s.",
                delete_after=5
            )



# ── Botão de Compra ───────────────────────────────────────────────────────────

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
        tipo     = item["tipo"]
        valor    = item.get("valor") or ""

        carteira = await get_ou_criar_carteira(user_id, guild_id)
        coins    = carteira.get("coins", 0)

        if coins < item["preco"]:
            await interaction.response.send_message(
                (await t(guild_id, "loja_sem_coins")).format(preco=item["preco"]),
                ephemeral=True
            )
            return

        # FIX: verificação de compra duplicada para cargo e título
        if tipo == "titulo":
            if carteira.get("titulo") == item["nome"]:
                return await interaction.response.send_message(
                    "❌ Você já possui este título equipado!", ephemeral=True
                )

        if tipo == "cargo" and valor:
            try:
                cargo_obj = interaction.guild.get_role(int(valor))
                if cargo_obj and cargo_obj in interaction.user.roles:
                    return await interaction.response.send_message(
                        "❌ Você já possui este cargo!", ephemeral=True
                    )
            except Exception:
                pass

        # Para anúncio: abre o modal ANTES de debitar (débito ocorre no on_submit)
        if tipo == "anuncio" and valor:
            modal = ModalAnuncio(valor, self.bot, user_id, guild_id, item)
            return await interaction.response.send_modal(modal)

        # FIX: débito centralizado aqui, após todas as validações
        await database.db_update(
            "carteira",
            {"user_id": user_id, "guild_id": guild_id},
            {"coins": coins - item["preco"]}
        )

        if tipo == "titulo":
            await database.db_update(
                "carteira",
                {"user_id": user_id, "guild_id": guild_id},
                {"titulo": item["nome"]}
            )

        elif tipo == "boost":
            duracao_h   = item.get("duracao_h") or 24
            expira      = int(time.time()) + duracao_h * 3600
            valor_bruto = valor or "2x_ambos;roxo"
            valor_boost = valor_bruto.split(";")[0]
            await database.db_update(
                "carteira",
                {"user_id": user_id, "guild_id": guild_id},
                {"boost_expira": expira, "boost_valor": valor_boost}
            )

        elif tipo == "cargo" and valor:
            try:
                cargo_id  = int(valor)
                cargo_obj = interaction.guild.get_role(cargo_id)
                if cargo_obj:
                    await interaction.user.add_roles(cargo_obj, reason="Compra na loja")
                    if item.get("duracao_h"):
                        expira = int(time.time()) + item["duracao_h"] * 3600
                        await database.db_insert("itens_ativos", {
                            "user_id":   user_id,
                            "guild_id":  guild_id,
                            "tipo":      "cargo",
                            "valor":     valor,
                            "expira_em": expira
                        })
                else:
                    # FIX: cargo não encontrado — estorna e avisa
                    await database.db_update(
                        "carteira",
                        {"user_id": user_id, "guild_id": guild_id},
                        {"coins": coins}
                    )
                    return await interaction.response.send_message(
                        "❌ Cargo não encontrado no servidor. Sua compra foi estornada.", ephemeral=True
                    )
            except discord.Forbidden:
                # FIX: sem permissão — estorna e avisa
                await database.db_update(
                    "carteira",
                    {"user_id": user_id, "guild_id": guild_id},
                    {"coins": coins}
                )
                return await interaction.response.send_message(
                    "❌ Não tenho permissão para dar este cargo. Avise um admin. Sua compra foi estornada.",
                    ephemeral=True
                )
            except Exception as e:
                print(f"❌ Erro ao dar cargo: {e}")
                await database.db_update(
                    "carteira",
                    {"user_id": user_id, "guild_id": guild_id},
                    {"coins": coins}
                )
                return await interaction.response.send_message(
                    "❌ Erro ao atribuir cargo. Sua compra foi estornada.", ephemeral=True
                )

        await interaction.response.send_message(
            (await t(guild_id, "loja_compra_ok")).format(item=item["nome"]),
            ephemeral=True
        )


# ── Botão de Navegação ────────────────────────────────────────────────────────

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
        nova_pagina = self.pagina_atual[0] + self.direcao

        # Trava: ignora cliques fora dos limites (clique rápido antes do disabled atualizar)
        if nova_pagina < 0 or nova_pagina >= self.total_paginas:
            await interaction.response.defer()
            return

        await interaction.response.defer()
        self.pagina_atual[0] = nova_pagina
        await self.enviar_pagina(interaction, self.pagina_atual[0])


# ── View principal ────────────────────────────────────────────────────────────

class LojaView(View):
    def __init__(self, itens_pagina, todos_itens, guild_id, pagina,
                 total_paginas, pagina_atual, bot, enviar_pagina):
        super().__init__(timeout=120)

        # Até 5 botões de compra na row 0, o 6º na row 1
        for item in itens_pagina[:5]:
            self.add_item(BotaoComprar(item, guild_id, bot, row=0))
        if len(itens_pagina) > 5:
            self.add_item(BotaoComprar(itens_pagina[5], guild_id, bot, row=1))

        # Navegação na row 1 (junto com o 6º item se existir) ou row 2
        nav_row = 1 if len(itens_pagina) <= 5 else 2
        if total_paginas > 1:
            self.add_item(BotaoNavegar(
                "◀", -1, pagina_atual, total_paginas,
                disabled=(pagina == 0),
                enviar_pagina=enviar_pagina,
                row=nav_row
            ))
            self.add_item(BotaoNavegar(
                "▶", +1, pagina_atual, total_paginas,
                disabled=(pagina >= total_paginas - 1),
                enviar_pagina=enviar_pagina,
                row=nav_row
            ))

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True