import io
import asyncio
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import discord
from discord.ext import commands, tasks
from discord.ui import View, Button, Modal, TextInput, Select

import database
from utils.visual import cores
from utils.emojis import emoji
from loja.pix import gerar_qr_pix_bytes
from loja.db_helpers import (
    buscar_produto, estoque_disponivel, buscar_variacoes,
    pedidos_do_ticket, produtos_comprariveis, checar_limite_pessoa,
    validar_cupom, registrar_uso_cupom, buscar_cupom,
)
from logs import logar_evento
from rate_limiter import rate_limiter

TIMEOUT_PAGAMENTO_MINUTOS = 30
STATUS_ABERTOS = ("aguardando_pagamento", "aguardando_confirmacao")
STATUS_LABELS = {
    "aguardando_pagamento":    "🟠 Aguardando pagamento",
    "aguardando_confirmacao":  "🔵 Aguardando confirmação",
    "confirmado":              "✅ Confirmado",
    "entregue":                "✅ Entregue",
    "cancelado":                "🚫 Cancelado",
    "expirado":                "⏰ Expirado (sem pagamento)",
}


def _formatar_reais(centavos: int) -> str:
    return f"R$ {centavos / 100:.2f}".replace(".", ",")


def _url_imagem_valida(url) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    url = url.strip()
    if any(char.isspace() for char in url):
        return False
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname)


def montar_embed_produto(produto: dict, estoque_disp, variacoes: list[dict] = None) -> discord.Embed:
    embed = discord.Embed(
        title=produto["nome"],
        description=produto.get("descricao") or "",
        color=cores.SUCESSO,
    )
    if variacoes:
        linhas = []
        for v in variacoes:
            nome_v = v.get("nome_variacao") or v["nome"]
            linhas.append(f"**{nome_v}** — {_formatar_reais(v['preco_centavos'])}")
        embed.add_field(name="Opções disponíveis", value="\n".join(linhas), inline=False)
    else:
        embed.add_field(name="Preço", value=_formatar_reais(produto["preco_centavos"]), inline=True)
        if estoque_disp is not None:
            embed.add_field(name="Estoque", value=str(estoque_disp) if estoque_disp > 0 else "Esgotado", inline=True)
    if _url_imagem_valida(produto.get("imagem_url")):
        embed.set_image(url=produto["imagem_url"].strip())
    embed.set_footer(text="Rogerinho Loja")
    return embed


async def _todas_variacoes_esgotadas(variacoes: list[dict]) -> bool:
    for v in variacoes:
        disp = await estoque_disponivel(v)
        if disp is None or disp > 0:
            return False
    return True


def _eh_staff_da_loja(config: dict, membro: discord.Member) -> bool:
    """Só admin do servidor ou quem tem o cargo configurado como staff da
    loja pode cancelar pedidos de outras pessoas e confirmar pagamentos —
    é a única barreira contra alguém confirmar o próprio pagamento falso."""
    if membro.guild_permissions.administrator:
        return True
    cargo_staff_id = config.get("loja_cargo_staff")
    if not cargo_staff_id:
        return False
    return any(str(r.id) == str(cargo_staff_id) for r in membro.roles)


async def _fechar_ticket(canal, delay: int = 10):
    await asyncio.sleep(delay)
    try:
        await canal.delete(reason="Pedido da loja encerrado")
    except Exception:
        pass


def _timestamp_discord(iso_str) -> str:
    """Converte o timestamp ISO do Supabase pro formato dinâmico do Discord —
    cada pessoa que olhar o canal de recibos vê no fuso dela, sem cálculo
    manual de hora nenhum."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        ts = int(dt.timestamp())
        return f"<t:{ts}:f> (<t:{ts}:R>)"
    except Exception:
        return "—"


def _view_recibo(pedido: dict, view_confirmar=None) -> View | None:
    """Monta a view do recibo: botão de confirmar (se veio) + link direto
    pro canal do ticket, pra staff já cair no comprovante do comprador."""
    canal_ticket_id = pedido.get("canal_ticket_id")
    if not canal_ticket_id and view_confirmar is None:
        return None
    view = view_confirmar if view_confirmar is not None else View(timeout=None)
    if canal_ticket_id:
        guild_id = pedido.get("guild_id")
        url = f"https://discord.com/channels/{guild_id}/{canal_ticket_id}"
        view.add_item(Button(label="🔗 Ver ticket", style=discord.ButtonStyle.link, url=url))
    return view


async def _logar_ticket(guild, config, canal_ticket_id, titulo, cor: int = cores.PRIMARIA,
                         nota: str = None, view=None, comprovante_url: str = None) -> bool:
    """Manda (ou atualiza) o recibo do TICKET INTEIRO no canal de recibos —
    um carrinho com vários produtos gera UMA SÓ mensagem, listando todos os
    itens, editada durante toda a vida do pedido (criado → pagou → confirmado
    → etc). Se vier `view` (ex: botão de confirmar pagamento), ela é anexada
    — e um botão de link pro canal do ticket sempre é adicionado.
    Retorna True se conseguiu mandar/atualizar, False caso contrário."""
    canal_id = config.get("loja_canal_pedidos")
    if not canal_id:
        return False
    canal = guild.get_channel(int(canal_id))
    if not canal:
        return False

    itens = await pedidos_do_ticket(canal_ticket_id)
    if not itens:
        return False

    user_id = itens[0].get("user_id")
    total = sum(p["valor_total_centavos"] for p in itens if p["status"] != "cancelado")

    linhas = []
    for p in itens:
        produto = await buscar_produto(p["produto_id"])
        nome = produto["nome"] if produto else "Produto removido"
        status_label = STATUS_LABELS.get(p["status"], p["status"])
        linhas.append(f"**{nome}** x{p['quantidade']} — {_formatar_reais(p['valor_total_centavos'])} · {status_label}")

    embed = discord.Embed(title=titulo, color=cor)
    embed.add_field(name=f"Itens ({len(itens)})", value="\n".join(linhas)[:1024], inline=False)
    embed.add_field(name="Total", value=_formatar_reais(total), inline=True)
    embed.add_field(name="Cliente", value=f"<@{user_id}>\n`{user_id}`", inline=True)
    embed.add_field(name="Ticket criado em", value=_timestamp_discord(itens[0].get("criado_em")), inline=True)
    if nota:
        embed.add_field(name="Detalhe", value=nota, inline=False)

    comprovante_final = comprovante_url or next((p.get("comprovante_url") for p in itens if p.get("comprovante_url")), None)
    if comprovante_final:
        embed.set_image(url=comprovante_final)

    pedido_para_link = {"canal_ticket_id": str(canal_ticket_id), "guild_id": itens[0]["guild_id"]}
    view_final = _view_recibo(pedido_para_link, view)

    msg_id = next((p.get("mensagem_recibo_id") for p in itens if p.get("mensagem_recibo_id")), None)
    if msg_id:
        try:
            msg = await canal.fetch_message(int(msg_id))
            await msg.edit(embed=embed, view=view_final)
            return True
        except (discord.NotFound, discord.Forbidden):
            pass  # mensagem antiga sumiu — cai no fallback de mandar uma nova
        except Exception as e:
            print(f"⚠️ Loja: erro ao editar recibo do ticket {canal_ticket_id}: {e}")

    try:
        msg = await canal.send(embed=embed, view=view_final)
        for p in itens:
            await database.db_update("loja_pedidos", {"id": p["id"]}, {"mensagem_recibo_id": str(msg.id)})
        return True
    except Exception as e:
        print(f"⚠️ Loja: erro ao logar ticket no canal admin: {e}")
        return False


async def _atualizar_anuncio_estoque(bot, produto_id: int):
    """Reflete o estoque disponível (real menos o que está reservado em
    tickets abertos) no anúncio publicado — chamado logo depois de qualquer
    evento que mexe nisso (pedido criado/cancelado/expirado), e também roda
    periodicamente pra pegar edições feitas direto no painel."""
    produto = await buscar_produto(produto_id)
    if not produto or not produto.get("publicado") or not produto.get("mensagem_anuncio_id"):
        return
    canal_id = produto.get("canal_anuncio_id")
    if not canal_id:
        return
    guild = bot.get_guild(int(produto["guild_id"]))
    if not guild:
        return
    canal = guild.get_channel(int(canal_id))
    if not canal:
        return

    try:
        await rate_limiter.acquire()  # garante espaçamento GLOBAL entre chamadas ao Discord
        msg = await canal.fetch_message(int(produto["mensagem_anuncio_id"]))
    except (discord.NotFound, discord.Forbidden):
        return
    except Exception as e:
        msg_erro = str(e)
        if len(msg_erro) > 180:
            msg_erro = msg_erro[:180] + "... (resposta truncada — provável rate limit do Discord/Cloudflare)"
        print(f"⚠️ Loja: erro ao buscar mensagem do anúncio (produto {produto_id}): {msg_erro}")
        return

    disp = await estoque_disponivel(produto)
    variacoes = await buscar_variacoes(produto["id"])
    embed = montar_embed_produto(produto, disp, variacoes)
    view = ComprarView(produto["id"])
    if variacoes:
        if await _todas_variacoes_esgotadas(variacoes):
            view.comprar_btn.disabled = True
            view.comprar_btn.label = "Esgotado"
            view.comprar_btn.style = discord.ButtonStyle.secondary
    elif disp is not None and disp <= 0:
        view.comprar_btn.disabled = True
        view.comprar_btn.label = "Esgotado"
        view.comprar_btn.style = discord.ButtonStyle.secondary

    try:
        await rate_limiter.acquire()  # garante espaçamento GLOBAL entre chamadas ao Discord
        await msg.edit(embed=embed, view=view)
        bot.add_view(view, message_id=msg.id)
    except Exception as e:
        print(f"⚠️ Loja: erro ao atualizar anúncio do produto {produto_id}: {e}")


async def _entregar_produto(guild, membro, produto, pedido) -> str:
    """Executa a entrega automática (cargo/DM) e retorna um resumo do que
    aconteceu, pra mostrar no ticket."""
    partes = []

    cargo_id = produto.get("cargo_id")
    if cargo_id and membro:
        cargo = guild.get_role(int(cargo_id))
        if cargo:
            try:
                await membro.add_roles(cargo, reason=f"Compra confirmada: {produto['nome']}")
                partes.append(f"cargo {cargo.mention} atribuído")
            except discord.Forbidden:
                partes.append("⚠️ não consegui atribuir o cargo (permissão do bot)")

    if produto.get("conteudo_entrega") and membro:
        try:
            await membro.send(
                f"🎉 Sua compra de **{produto['nome']}** (x{pedido['quantidade']}) foi confirmada!\n\n"
                f"{produto['conteudo_entrega']}"
            )
            partes.append("entregue por DM")
        except discord.Forbidden:
            partes.append("⚠️ não consegui mandar DM (privado fechado) — entregue manualmente pro comprador")

    if produto.get("entrega_manual") or not produto.get("conteudo_entrega"):
        if not cargo_id:
            partes.append("⚠️ entrega manual — envie o produto pro comprador")

    return " · ".join(partes) if partes else "Confirmado."


# ── Modal: quantidade + e-mail opcional ──────────────────────────────────────

class QuantidadeModal(Modal, title="Finalizar compra"):
    quantidade = TextInput(label="Quantidade", default="1", max_length=3, required=True)
    cupom = TextInput(label="Cupom de desconto (opcional)", required=False, max_length=40)
    email = TextInput(label="E-mail (opcional, reforço de entrega)", required=False, max_length=100)

    def __init__(self, produto: dict, estoque_disp, ticket_existente: discord.TextChannel = None):
        super().__init__()
        self.produto = produto
        self.estoque_disp = estoque_disp
        self.ticket_existente = ticket_existente  # se vier preenchido, é "adicionar ao carrinho" em vez de criar ticket novo

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            qtd = int(self.quantidade.value.strip())
            if qtd <= 0:
                raise ValueError
        except ValueError:
            await interaction.followup.send("❌ Quantidade inválida — use um número inteiro maior que 0.", ephemeral=True)
            return

        if self.estoque_disp is not None and qtd > self.estoque_disp:
            await interaction.followup.send(
                f"❌ Só temos {self.estoque_disp} unidade(s) disponível(is) agora.", ephemeral=True)
            return

        erro_limite = await checar_limite_pessoa(self.produto, interaction.user.id, qtd)
        if erro_limite:
            await interaction.followup.send(erro_limite, ephemeral=True)
            return

        cupom_dict = None
        valor_total = self.produto["preco_centavos"] * qtd
        codigo_cupom = self.cupom.value.strip() if self.cupom.value else None
        if codigo_cupom:
            cupom_dict, valor_total, erro_cupom = await validar_cupom(interaction.guild.id, codigo_cupom, valor_total)
            if erro_cupom:
                await interaction.followup.send(f"⚠️ {erro_cupom} O pedido vai seguir sem o desconto.", ephemeral=True)
                cupom_dict = None
                valor_total = self.produto["preco_centavos"] * qtd

        email_val = self.email.value.strip() if self.email.value else None
        if self.ticket_existente:
            await adicionar_item_ao_carrinho(
                interaction, self.ticket_existente, self.produto, qtd, valor_total, cupom_dict, email_val,
            )
        else:
            await criar_ticket_compra(interaction, self.produto, qtd, email_val, valor_total, cupom_dict)


# ── View: seletor de variação (P/M/G, planos, etc) ────────────────────────────

class VariacaoSelect(Select):
    def __init__(self, variacoes: list[dict]):
        options = [
            discord.SelectOption(
                label=(v.get("nome_variacao") or v["nome"])[:100],
                value=str(v["id"]),
                description=_formatar_reais(v["preco_centavos"]),
            )
            for v in variacoes[:25]
        ]
        super().__init__(placeholder="Escolha uma opção...", options=options)

    async def callback(self, interaction: discord.Interaction):
        variacao = await buscar_produto(int(self.values[0]))
        if not variacao or not variacao.get("ativo"):
            await interaction.response.send_message("❌ Essa opção não está mais disponível.", ephemeral=True)
            return
        disp = await estoque_disponivel(variacao)
        if disp is not None and disp <= 0:
            await interaction.response.send_message("❌ Essa opção está esgotada no momento.", ephemeral=True)
            return
        await interaction.response.send_modal(QuantidadeModal(variacao, disp))


class VariacaoSelectView(View):
    def __init__(self, variacoes: list[dict]):
        super().__init__(timeout=120)
        self.add_item(VariacaoSelect(variacoes))


# ── View: seletor de produto pra adicionar num carrinho já aberto ────────────

class ProdutoCarrinhoSelect(Select):
    def __init__(self, produtos: list[dict], ticket_existente: discord.TextChannel):
        self.ticket_existente = ticket_existente
        options = [
            discord.SelectOption(
                label=(p.get("nome_variacao") or p["nome"])[:100],
                value=str(p["id"]),
                description=_formatar_reais(p["preco_centavos"]),
            )
            for p in produtos[:25]
        ]
        super().__init__(placeholder="Escolha um produto...", options=options)

    async def callback(self, interaction: discord.Interaction):
        produto = await buscar_produto(int(self.values[0]))
        if not produto or not produto.get("ativo"):
            await interaction.response.send_message("❌ Esse produto não está mais disponível.", ephemeral=True)
            return
        disp = await estoque_disponivel(produto)
        if disp is not None and disp <= 0:
            await interaction.response.send_message("❌ Esse produto está esgotado no momento.", ephemeral=True)
            return
        await interaction.response.send_modal(QuantidadeModal(produto, disp, ticket_existente=self.ticket_existente))


class ProdutoCarrinhoSelectView(View):
    def __init__(self, produtos: list[dict], ticket_existente: discord.TextChannel):
        super().__init__(timeout=120)
        self.add_item(ProdutoCarrinhoSelect(produtos, ticket_existente))


# ── View: botão "Comprar" no anúncio (persistente) ───────────────────────────

class ComprarView(View):
    def __init__(self, produto_id: int):
        super().__init__(timeout=None)
        self.produto_id = produto_id
        self.comprar_btn.custom_id = f"loja_comprar:{produto_id}"

    @discord.ui.button(label="Comprar", emoji="🛒", style=discord.ButtonStyle.success)
    async def comprar_btn(self, interaction: discord.Interaction, button: Button):
        produto = await buscar_produto(self.produto_id)
        if not produto or not produto.get("ativo"):
            await interaction.response.send_message("❌ Esse produto não está mais disponível.", ephemeral=True)
            return

        variacoes = await buscar_variacoes(self.produto_id)
        if variacoes:
            if await _todas_variacoes_esgotadas(variacoes):
                await interaction.response.send_message("❌ Todas as opções estão esgotadas no momento.", ephemeral=True)
                return
            await interaction.response.send_message(
                "Escolha uma opção abaixo:", view=VariacaoSelectView(variacoes), ephemeral=True,
            )
            return

        disp = await estoque_disponivel(produto)
        if disp is not None and disp <= 0:
            await interaction.response.send_message("❌ Esse produto está esgotado no momento.", ephemeral=True)
            return
        await interaction.response.send_modal(QuantidadeModal(produto, disp))


# ── Criação do ticket ─────────────────────────────────────────────────────────

async def criar_ticket_compra(interaction: discord.Interaction, produto: dict, quantidade: int, email,
                               valor_total: int = None, cupom_dict: dict = None):
    guild = interaction.guild
    config = await database.get_config(str(guild.id)) or {}

    categoria_id = config.get("loja_categoria_ticket")
    categoria = guild.get_channel(int(categoria_id)) if categoria_id else None

    cargo_staff_id = config.get("loja_cargo_staff")
    cargo_staff = guild.get_role(int(cargo_staff_id)) if cargo_staff_id else None

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
    }
    if cargo_staff:
        overwrites[cargo_staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

    nome_canal = f"pedido-{produto['nome']}-{interaction.user.name}"
    nome_canal = "".join(c for c in nome_canal if c.isalnum() or c in "-_").lower()[:95] or "pedido"

    try:
        canal = await guild.create_text_channel(
            name=nome_canal, category=categoria, overwrites=overwrites,
            reason=f"Pedido de compra: {produto['nome']}",
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "❌ Não consegui criar o canal do pedido — o bot precisa da permissão de **Gerenciar Canais**.",
            ephemeral=True)
        return

    valor_total = valor_total if valor_total is not None else produto["preco_centavos"] * quantidade
    expira_em = datetime.now(timezone.utc) + timedelta(minutes=TIMEOUT_PAGAMENTO_MINUTOS)

    resultado = await database.db_insert("loja_pedidos", {
        "guild_id":              str(guild.id),
        "produto_id":            produto["id"],
        "user_id":               str(interaction.user.id),
        "quantidade":            quantidade,
        "valor_total_centavos":  valor_total,
        "email_comprador":       email,
        "canal_ticket_id":       str(canal.id),
        "status":                "aguardando_pagamento",
        "expira_em":             expira_em.isoformat(),
        "cupom_codigo":          cupom_dict["codigo"] if cupom_dict else None,
    })
    if not resultado:
        await interaction.followup.send("❌ Erro ao criar o pedido. Tenta de novo em instantes.", ephemeral=True)
        await canal.delete()
        return

    await canal.send(content=interaction.user.mention)
    await interaction.followup.send(f"✅ Pedido criado! Acesse {canal.mention}", ephemeral=True)
    await _atualizar_anuncio_estoque(interaction.client, produto["id"])
    await _atualizar_mensagem_ticket(guild, canal, config)


async def adicionar_item_ao_carrinho(interaction: discord.Interaction, canal: discord.TextChannel, produto: dict,
                                      quantidade: int, valor_total: int, cupom_dict: dict, email):
    """Acrescenta mais um item ao MESMO ticket (carrinho) — em vez de abrir
    um canal novo, só cria mais uma linha de pedido presa ao ticket atual e
    atualiza a ÚNICA mensagem de Pix do ticket com o novo total (nunca manda
    um QR novo, sempre edita o mesmo, pra não poluir o canal)."""
    guild = interaction.guild
    config = await database.get_config(str(guild.id)) or {}
    expira_em = datetime.now(timezone.utc) + timedelta(minutes=TIMEOUT_PAGAMENTO_MINUTOS)

    resultado = await database.db_insert("loja_pedidos", {
        "guild_id":              str(guild.id),
        "produto_id":            produto["id"],
        "user_id":               str(interaction.user.id),
        "quantidade":            quantidade,
        "valor_total_centavos":  valor_total,
        "email_comprador":       email,
        "canal_ticket_id":       str(canal.id),
        "status":                "aguardando_pagamento",
        "expira_em":             expira_em.isoformat(),
        "cupom_codigo":          cupom_dict["codigo"] if cupom_dict else None,
    })
    if not resultado:
        await interaction.followup.send("❌ Erro ao adicionar o item. Tenta de novo em instantes.", ephemeral=True)
        return

    await interaction.followup.send(f"✅ Item adicionado ao seu pedido em {canal.mention}!", ephemeral=True)
    await _atualizar_anuncio_estoque(interaction.client, produto["id"])
    await _atualizar_mensagem_ticket(guild, canal, config)


async def _atualizar_mensagem_ticket(guild: discord.Guild, canal: discord.TextChannel, config: dict):
    """UMA única mensagem no ticket — lista todos os itens do carrinho, o
    total a pagar e o QR Pix (com o Copia-e-Cola dentro do próprio embed).
    Sempre EDITA essa mesma mensagem (trocando até a imagem do QR) em vez de
    mandar uma nova a cada item adicionado, pra não poluir o canal."""
    itens = await pedidos_do_ticket(canal.id)
    itens_ativos = [p for p in itens if p["status"] != "cancelado"]
    if not itens_ativos:
        return

    pendentes = [p for p in itens_ativos if p["status"] == "aguardando_pagamento"]
    total_pendente = sum(p["valor_total_centavos"] for p in pendentes)

    linhas = []
    for p in itens_ativos:
        produto = await buscar_produto(p["produto_id"])
        nome = produto["nome"] if produto else "Produto removido"
        status_label = STATUS_LABELS.get(p["status"], p["status"])
        desconto_txt = f" 🎟️`{p['cupom_codigo']}`" if p.get("cupom_codigo") else ""
        linhas.append(f"**{nome}** x{p['quantidade']} — {_formatar_reais(p['valor_total_centavos'])}{desconto_txt} · {status_label}")

    embed = discord.Embed(title="🧾 Seu pedido", description="\n".join(linhas), color=cores.INFO)
    embed.add_field(name="Total a pagar agora", value=_formatar_reais(total_pendente) if total_pendente else "Nada pendente ✅")
    if len(itens_ativos) > 1:
        embed.set_footer(text=f"{len(itens_ativos)} item(ns) neste pedido")

    arquivo_qr = None
    chave_pix = config.get("loja_chave_pix")
    if total_pendente > 0 and chave_pix:
        try:
            imagem_bytes, payload_texto = gerar_qr_pix_bytes(
                chave_pix,
                config.get("loja_nome_recebedor") or guild.name,
                config.get("loja_cidade_recebedor") or "BR",
                total_pendente, txid="***",
            )
            arquivo_qr = discord.File(fp=io.BytesIO(imagem_bytes), filename="pix_qr.png")
            embed.set_image(url="attachment://pix_qr.png")
            embed.add_field(name="Pix Copia e Cola", value=f"```{payload_texto[:1000]}```", inline=False)
        except Exception as e:
            print(f"⚠️ Loja: erro ao gerar QR Pix do carrinho: {e}")
    elif total_pendente > 0 and not chave_pix:
        embed.add_field(name="⚠️ Aviso", value="Chave Pix não configurada — fale com um administrador.", inline=False)

    view_ticket = TicketCompraView(canal.id)
    if not pendentes:
        view_ticket.ja_paguei_btn.disabled = True
        view_ticket.cancelar_btn.disabled = True

    msg_id = next((p.get("mensagem_resumo_id") for p in itens if p.get("mensagem_resumo_id")), None)
    msg = None
    if msg_id:
        try:
            msg = await canal.fetch_message(int(msg_id))
            await msg.edit(embed=embed, view=view_ticket, attachments=[arquivo_qr] if arquivo_qr else [])
        except (discord.NotFound, discord.Forbidden):
            msg = None
        except Exception as e:
            print(f"⚠️ Loja: erro ao editar mensagem do ticket: {e}")
            msg = None

    if not msg:
        try:
            kwargs = {"embed": embed, "view": view_ticket}
            if arquivo_qr:
                kwargs["file"] = arquivo_qr
            msg = await canal.send(**kwargs)
        except Exception as e:
            print(f"⚠️ Loja: erro ao mandar mensagem do ticket: {e}")
            return

    for p in itens:
        await database.db_update("loja_pedidos", {"id": p["id"]}, {"mensagem_resumo_id": str(msg.id)})


# ── View: botões dentro do ticket (Já paguei / Cancelar) — persistente ───────

class TicketCompraView(View):
    def __init__(self, canal_id: int):
        super().__init__(timeout=None)
        self.canal_id = int(canal_id)
        self.ja_paguei_btn.custom_id = f"loja_ja_paguei:{self.canal_id}"
        self.adicionar_btn.custom_id = f"loja_add_carrinho:{self.canal_id}"
        self.cancelar_btn.custom_id = f"loja_cancelar:{self.canal_id}"

    @discord.ui.button(label="Já paguei", emoji=emoji("confirmado", "✅"), style=discord.ButtonStyle.success)
    async def ja_paguei_btn(self, interaction: discord.Interaction, button: Button):
        # Defer logo de cara: o que vem depois (vários updates no banco,
        # editar a mensagem do ticket, logar no canal de pedidos) pode
        # passar dos 3s que o Discord dá pra responder, e a interação
        # expira ("Unknown interaction", 404) — igual aconteceu no
        # cancelar_btn.
        await interaction.response.defer()

        itens = await pedidos_do_ticket(self.canal_id)
        pendentes = [p for p in itens if p["status"] == "aguardando_pagamento"]
        if not pendentes:
            await interaction.followup.send("Não há nada pendente de pagamento nesse ticket.", ephemeral=True)
            return

        config = await database.get_config(str(interaction.guild.id)) or {}
        cargo_staff_id = config.get("loja_cargo_staff")
        mencao_staff = f"<@&{cargo_staff_id}>" if cargo_staff_id else "@staff (nenhum cargo configurado)"

        # Marca TODOS os itens pendentes de uma vez só — o comprador não
        # precisa avisar item por item, mesmo com 10 produtos no carrinho.
        for item in pendentes:
            await database.db_update("loja_pedidos", {"id": item["id"]}, {"status": "aguardando_confirmacao"})

        view_confirmar = ConfirmarPagamentoView(self.canal_id)
        enviado = await _logar_ticket(
            interaction.guild, config, self.canal_id, "💰 Comprador avisou que pagou", cor=cores.INFO,
            nota=f"{mencao_staff} aguardando o comprovante do comprador.", view=view_confirmar,
        )
        await _atualizar_mensagem_ticket(interaction.guild, interaction.channel, config)

        if enviado:
            await interaction.followup.send(
                "✅ Beleza! Agora **poste aqui neste canal o comprovante do pagamento** "
                "(print ou foto) — assim que chegar, a staff já confirma mais rápido."
            )
        else:
            await interaction.followup.send(
                f"{mencao_staff} o comprador avisou que já pagou.\n"
                f"📎 **Poste aqui o comprovante do pagamento** pra staff confirmar mais rápido.\n"
                f"-# ⚠️ Configure o canal de recibos no painel pra centralizar isso por lá.",
                view=view_confirmar,
            )

    @discord.ui.button(label="Adicionar produto", emoji="➕", style=discord.ButtonStyle.secondary)
    async def adicionar_btn(self, interaction: discord.Interaction, button: Button):
        itens = await pedidos_do_ticket(self.canal_id)
        if not itens or not any(p["status"] in STATUS_ABERTOS for p in itens):
            await interaction.response.send_message("Esse ticket já foi encerrado.", ephemeral=True)
            return
        if str(interaction.user.id) != itens[0]["user_id"]:
            await interaction.response.send_message("Só quem fez o pedido pode adicionar mais itens.", ephemeral=True)
            return

        produtos = await produtos_comprariveis(interaction.guild.id)
        if not produtos:
            await interaction.response.send_message("Não há mais produtos disponíveis pra adicionar.", ephemeral=True)
            return
        await interaction.response.send_message(
            "Escolha mais um produto pra adicionar a esse pedido:",
            view=ProdutoCarrinhoSelectView(produtos, interaction.channel), ephemeral=True,
        )

    @discord.ui.button(label="Cancelar", emoji=emoji("triste", "❌"), style=discord.ButtonStyle.danger)
    async def cancelar_btn(self, interaction: discord.Interaction, button: Button):
        # Mesmo motivo do ja_paguei_btn: sem o defer, o update no banco +
        # atualizar anúncio + logar no canal facilmente passa dos 3s, a
        # interação expira e o followup.send quebra com "Unknown
        # interaction" — foi exatamente isso que apareceu nos logs. Com
        # isso o pedido cancelava certinho, mas a pessoa não via
        # confirmação nenhuma e o canal do ticket nunca fechava sozinho
        # (a linha do _fechar_ticket nem chegava a rodar).
        await interaction.response.defer()

        itens = await pedidos_do_ticket(self.canal_id)
        abertos = [p for p in itens if p["status"] in STATUS_ABERTOS]
        if not abertos:
            await interaction.followup.send("Esse pedido já foi encerrado.", ephemeral=True)
            return

        config = await database.get_config(str(interaction.guild.id)) or {}
        eh_staff = _eh_staff_da_loja(config, interaction.user)
        dono_id = itens[0]["user_id"]
        if str(interaction.user.id) != dono_id and not eh_staff:
            await interaction.followup.send("Só quem fez o pedido (ou o staff) pode cancelar.", ephemeral=True)
            return

        for item in abertos:
            await database.db_update("loja_pedidos", {"id": item["id"]}, {"status": "cancelado"})
        # Deduplica: se o carrinho tinha 2x do mesmo produto, atualiza o
        # anúncio dele só 1 vez (evita rajada de requisições repetidas pro
        # Discord, que pode disparar rate limit do Cloudflare).
        for produto_id in {item["produto_id"] for item in abertos}:
            await _atualizar_anuncio_estoque(interaction.client, produto_id)

        nota = None
        if str(interaction.user.id) != dono_id:
            nota = f"Cancelado pela staff: {interaction.user.mention}"
        await _logar_ticket(interaction.guild, config, self.canal_id, "🚫 Pedido cancelado", cor=cores.ERRO, nota=nota)

        await interaction.followup.send("🚫 Pedido cancelado. Esse canal vai fechar em instantes.")
        asyncio.create_task(_fechar_ticket(interaction.channel, delay=10))


# ── View: botão de confirmação (só staff) — persistente ──────────────────────

# ── Avaliação pós-compra (DM pro comprador depois da entrega) ────────────────

def _estrelas(nota: int) -> str:
    return "⭐" * nota + "☆" * (5 - nota)


class AvaliacaoModal(Modal, title="Avaliar sua compra"):
    nota = TextInput(label="Nota (de 1 a 5)", max_length=1, required=True, placeholder="5")
    comentario = TextInput(label="Comentário (opcional)", required=False, max_length=300, style=discord.TextStyle.paragraph)

    def __init__(self, canal_ticket_id: int, guild_id: int):
        super().__init__()
        self.canal_ticket_id = canal_ticket_id
        self.guild_id = guild_id

    async def on_submit(self, interaction: discord.Interaction):
        try:
            nota_val = int(self.nota.value.strip())
            if not (1 <= nota_val <= 5):
                raise ValueError
        except ValueError:
            await interaction.response.send_message("❌ A nota precisa ser um número de 1 a 5.", ephemeral=True)
            return

        existente = await database.db_select("loja_avaliacoes", {"canal_ticket_id": str(self.canal_ticket_id)})
        if existente:
            await interaction.response.send_message("Você já avaliou essa compra — valeu! 🙏", ephemeral=True)
            return

        itens = await pedidos_do_ticket(self.canal_ticket_id)
        nomes = []
        for p in itens:
            if p["status"] in ("confirmado", "entregue"):
                produto = await buscar_produto(p["produto_id"])
                nomes.append(produto["nome"] if produto else "Produto removido")
        produtos_txt = ", ".join(nomes) if nomes else None

        await database.db_insert("loja_avaliacoes", {
            "guild_id": str(self.guild_id),
            "canal_ticket_id": str(self.canal_ticket_id),
            "produtos_nomes": produtos_txt,
            "user_id": str(interaction.user.id),
            "nota": nota_val,
            "comentario": self.comentario.value.strip() if self.comentario.value else None,
        })
        await interaction.response.send_message(f"✅ Valeu pela avaliação! {_estrelas(nota_val)}", ephemeral=True)

        try:
            guild = interaction.client.get_guild(self.guild_id)
            config = await database.get_config(str(self.guild_id)) or {}
            canal_id = config.get("loja_canal_avaliacoes")
            if guild and canal_id:
                canal = guild.get_channel(int(canal_id))
                if canal:
                    embed = discord.Embed(
                        title=f"{_estrelas(nota_val)}",
                        description=self.comentario.value.strip() if self.comentario.value else None,
                        color=cores.PREMIUM,
                    )
                    embed.add_field(name="Produto(s)", value=produtos_txt or "—", inline=True)
                    embed.set_footer(text="Avaliação de compra na loja")
                    await canal.send(embed=embed)
        except Exception as e:
            print(f"⚠️ Loja: erro ao publicar avaliação no canal: {e}")


class AvaliacaoView(View):
    def __init__(self, canal_ticket_id: int, guild_id: int):
        super().__init__(timeout=None)
        self.canal_ticket_id = int(canal_ticket_id)
        self.guild_id = guild_id
        self.avaliar_btn.custom_id = f"loja_avaliar:{self.canal_ticket_id}"

    @discord.ui.button(label="Avaliar essa compra", emoji="⭐", style=discord.ButtonStyle.primary)
    async def avaliar_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(AvaliacaoModal(self.canal_ticket_id, self.guild_id))


async def _pedir_avaliacao(membro: discord.Member, canal_ticket_id: int, guild_id: int, nomes_produtos: list[str]):
    """Manda UMA ÚNICA DM pro comprador pedindo pra avaliar a compra depois
    que os produtos foram entregues — mesmo com vários itens no carrinho, é
    só um pedido de avaliação, cobrindo o pedido inteiro. Se a DM estiver
    fechada, só ignora — não é bloqueante pro fluxo de confirmação."""
    if not membro:
        return
    try:
        produtos_txt = ", ".join(nomes_produtos) if nomes_produtos else "sua compra"
        embed = discord.Embed(
            title="⭐ Como foi sua experiência?",
            description=f"Sua compra de **{produtos_txt}** foi entregue. Conta pra gente como foi:",
            color=cores.PREMIUM,
        )
        await membro.send(embed=embed, view=AvaliacaoView(canal_ticket_id, guild_id))
    except (discord.Forbidden, discord.HTTPException):
        pass


class ConfirmarPagamentoView(View):
    def __init__(self, canal_id: int):
        super().__init__(timeout=None)
        self.canal_id = int(canal_id)
        self.confirmar_btn.custom_id = f"loja_confirmar:{self.canal_id}"

    @discord.ui.button(label="Confirmar pagamento", emoji=emoji("aprovado", "✅"), style=discord.ButtonStyle.success)
    async def confirmar_btn(self, interaction: discord.Interaction, button: Button):
        config = await database.get_config(str(interaction.guild.id)) or {}
        if not _eh_staff_da_loja(config, interaction.user):
            await interaction.response.send_message("❌ Só o staff configurado da loja pode confirmar pagamentos.", ephemeral=True)
            return

        itens = await pedidos_do_ticket(self.canal_id)
        pendentes = [p for p in itens if p["status"] == "aguardando_confirmacao"]
        if not pendentes:
            await interaction.response.send_message("Esse pedido já foi processado.", ephemeral=True)
            return

        await interaction.response.defer()

        membro = interaction.guild.get_member(int(pendentes[0]["user_id"]))
        nomes_produtos = []
        resultados = []
        for pedido in pendentes:
            produto = await buscar_produto(pedido["produto_id"])
            if not produto:
                await database.db_update("loja_pedidos", {"id": pedido["id"]}, {"status": "confirmado"})
                resultados.append(f"⚠️ Pedido #{pedido['id']}: produto removido do catálogo, confira manualmente.")
                continue

            if produto.get("estoque") is not None:
                novo_estoque = max(0, produto["estoque"] - pedido["quantidade"])
                await database.db_update("loja_produtos", {"id": produto["id"]}, {"estoque": novo_estoque})

            await database.db_update("loja_pedidos", {"id": pedido["id"]}, {
                "status": "confirmado",
                "confirmado_por": str(interaction.user.id),
                "confirmado_em": datetime.now(timezone.utc).isoformat(),
            })

            if pedido.get("cupom_codigo"):
                cupom = await buscar_cupom(interaction.guild.id, pedido["cupom_codigo"])
                if cupom:
                    await registrar_uso_cupom(cupom["id"])

            resultado_entrega = await _entregar_produto(interaction.guild, membro, produto, pedido)
            await database.db_update("loja_pedidos", {"id": pedido["id"]}, {"status": "entregue"})
            nomes_produtos.append(f"{produto['nome']} x{pedido['quantidade']}")
            resultados.append(f"**{produto['nome']}** x{pedido['quantidade']} — {resultado_entrega}")

        # Deduplica por produto (mesmo esquema do cancelar_btn) — evita
        # buscar a mesma mensagem de anúncio várias vezes seguidas.
        for produto_id in {p["produto_id"] for p in pendentes}:
            await _atualizar_anuncio_estoque(interaction.client, produto_id)

        resumo_entrega = "\n".join(resultados)
        await interaction.followup.send(f"✅ Confirmado!\n{resumo_entrega}")
        await _logar_ticket(interaction.guild, config, self.canal_id, "✅ Pagamento confirmado", cor=cores.SUCESSO,
                             nota=f"Confirmado por {interaction.user.mention}\n{resumo_entrega}")

        # O clique pode ter vindo do canal de recibos (fluxo normal) ou do
        # próprio ticket (fallback sem recibos configurado) — em qualquer
        # caso, quem precisa saber é o comprador, lá no ticket dele.
        ticket_canal = interaction.guild.get_channel(self.canal_id)
        if ticket_canal and ticket_canal.id != interaction.channel.id:
            try:
                await ticket_canal.send(f"✅ Pagamento confirmado!\n{resumo_entrega}")
            except Exception:
                pass

        # Uma ÚNICA avaliação por ticket — mesmo que o carrinho tenha vários
        # produtos, o comprador só recebe UM pedido de avaliação.
        await _pedir_avaliacao(membro, self.canal_id, int(pendentes[0]["guild_id"]), nomes_produtos)

        # Só fecha o ticket se não sobrou nenhum outro item aberto nesse
        # mesmo carrinho — senão os outros itens ainda em aberto ficam sem canal.
        canal_ref = ticket_canal or interaction.channel
        if canal_ref:
            itens_atualizados = await pedidos_do_ticket(canal_ref.id)
            ainda_abertos = [p for p in itens_atualizados if p["status"] in STATUS_ABERTOS]
            await _atualizar_mensagem_ticket(interaction.guild, canal_ref, config)
            if not ainda_abertos:
                try:
                    await canal_ref.send("Esse canal vai fechar em instantes.")
                except Exception:
                    pass
                asyncio.create_task(_fechar_ticket(canal_ref, delay=30))


# ── Setup: tasks + reidratação de views (chamado a partir do main.py) ────────

def registrar(bot):

    @bot.command(name="meuspedidos", aliases=["meupedido", "pedidos", "historicoloja"])
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def meuspedidos(ctx: commands.Context):
        if not ctx.guild:
            await ctx.send("Esse comando só funciona dentro de um servidor.")
            return

        pedidos = await database.db_select("loja_pedidos", {
            "guild_id": str(ctx.guild.id), "user_id": str(ctx.author.id),
        })
        if not pedidos:
            await ctx.send("Você ainda não fez nenhum pedido na loja desse servidor.")
            return

        pedidos = sorted(pedidos, key=lambda p: p.get("criado_em") or "", reverse=True)[:10]
        embed = discord.Embed(title=f"🧾 Seus pedidos em {ctx.guild.name}", color=cores.INFO)
        for p in pedidos:
            produto = await buscar_produto(p["produto_id"])
            nome_produto = produto["nome"] if produto else "Produto removido"
            status_label = STATUS_LABELS.get(p["status"], p["status"])
            embed.add_field(
                name=f"#{p['id']} — {nome_produto}",
                value=f"{status_label} · {_formatar_reais(p['valor_total_centavos'])} · {_timestamp_discord(p.get('criado_em'))}",
                inline=False,
            )
        embed.set_footer(text="Mostrando os 10 pedidos mais recentes")

        try:
            await ctx.author.send(embed=embed)
            await ctx.send("📬 Te mandei no privado!", delete_after=6)
        except discord.Forbidden:
            await ctx.send(embed=embed)  # DM fechada — manda aqui mesmo

    @meuspedidos.error
    async def meuspedidos_error(ctx, error):
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"⏳ Calma! Tente de novo em {error.retry_after:.1f}s.", delete_after=5)

    @tasks.loop(minutes=1)
    async def publicar_produtos_pendentes():
        try:
            produtos = await database.db_select("loja_produtos", {"publicado": True})
            for produto in produtos:
                if produto.get("mensagem_anuncio_id"):
                    continue
                if produto.get("produto_pai_id"):
                    continue  # variação (P/M/G, plano, etc) não vira anúncio próprio — quem publica é o produto-pai
                canal_id = produto.get("canal_anuncio_id")
                if not canal_id:
                    continue
                guild = bot.get_guild(int(produto["guild_id"]))
                if not guild:
                    continue
                canal = guild.get_channel(int(canal_id))
                if not canal:
                    continue
                disp = await estoque_disponivel(produto)
                variacoes = await buscar_variacoes(produto["id"])
                if produto.get("imagem_url") and not _url_imagem_valida(produto["imagem_url"]):
                    print(f"⚠️ Loja: imagem inválida no produto {produto['id']}; anúncio será publicado sem imagem.")
                embed = montar_embed_produto(produto, disp, variacoes)
                view = ComprarView(produto["id"])
                try:
                    await rate_limiter.acquire()  # garante espaçamento GLOBAL entre chamadas ao Discord
                    msg = await canal.send(embed=embed, view=view)
                    await database.db_update("loja_produtos", {"id": produto["id"]}, {"mensagem_anuncio_id": str(msg.id)})
                    bot.add_view(view, message_id=msg.id)
                except discord.Forbidden:
                    print(f"⚠️ Loja: sem permissão pra publicar no canal {canal_id} (guild {produto['guild_id']})")
                    await logar_evento(bot, produto["guild_id"], "❌ Erro ao publicar produto",
                                        f"Sem permissão pra publicar em <#{canal_id}>. Verifique as permissões do bot.")
                except discord.HTTPException as e:
                    print(f"⚠️ Loja: erro ao publicar produto {produto['id']}; produto ignorado nesta rodada: {e}")
        except Exception as e:
            print(f"❌ Loja: erro publicar_produtos_pendentes: {e}")

    @tasks.loop(minutes=5)
    async def expirar_pedidos_pendentes():
        try:
            agora = datetime.now(timezone.utc)
            abertos = []
            for status in STATUS_ABERTOS:
                abertos.extend(await database.db_select("loja_pedidos", {"status": status}))

            produtos_para_atualizar = set()
            for pedido in abertos:
                expira_em_str = pedido.get("expira_em")
                if not expira_em_str:
                    continue
                try:
                    expira_em = datetime.fromisoformat(expira_em_str.replace("Z", "+00:00"))
                except Exception:
                    continue
                if expira_em >= agora:
                    continue

                await database.db_update("loja_pedidos", {"id": pedido["id"]}, {"status": "expirado"})
                produtos_para_atualizar.add(pedido["produto_id"])

                guild = bot.get_guild(int(pedido["guild_id"]))
                if guild:
                    config = await database.get_config(str(guild.id)) or {}
                    await _logar_ticket(guild, config, pedido["canal_ticket_id"],
                                        "⏰ Item expirado (sem pagamento)", cor=cores.AVISO)

                canal_id = pedido.get("canal_ticket_id")
                if not canal_id:
                    continue
                canal = guild.get_channel(int(canal_id)) if guild else None
                if not canal:
                    continue

                # Só fecha o canal se não sobrou nenhum outro item aberto
                # nesse mesmo carrinho — senão os outros itens perdem o ticket.
                itens_ticket = await pedidos_do_ticket(canal_id)
                ainda_abertos = [p for p in itens_ticket if p["status"] in STATUS_ABERTOS]
                await _atualizar_mensagem_ticket(guild, canal, config)
                if not ainda_abertos:
                    try:
                        await canal.send("⏰ Esse pedido expirou por falta de pagamento. Esse canal vai fechar agora.")
                    except Exception:
                        pass
                    asyncio.create_task(_fechar_ticket(canal, delay=10))

            # Deduplica por produto (mesmo esquema do confirmar/cancelar) —
            # evita rajada de fetch_message repetido pro mesmo anúncio.
            for produto_id in produtos_para_atualizar:
                await _atualizar_anuncio_estoque(bot, produto_id)
        except Exception as e:
            print(f"❌ Loja: erro expirar_pedidos_pendentes: {e}")

    @tasks.loop(minutes=3)
    async def atualizar_anuncios_estoque():
        """Rede de segurança: os pontos que mexem em estoque/reserva (criar,
        cancelar, expirar) já atualizam o anúncio na hora — essa task pega o
        que passar batido, incluindo estoque editado direto no painel."""
        try:
            produtos = await database.db_select("loja_produtos", {"publicado": True})
            for produto in produtos:
                if produto.get("mensagem_anuncio_id"):
                    await _atualizar_anuncio_estoque(bot, produto["id"])
        except Exception as e:
            print(f"❌ Loja: erro atualizar_anuncios_estoque: {e}")

    async def on_message_comprovante(message: discord.Message):
        """Escuta os canais de ticket da loja: se o COMPRADOR postar uma
        imagem enquanto o pedido está aguardando confirmação, guarda como
        comprovante, atualiza o recibo (mesma mensagem, editada) e avisa
        no ticket que já foi recebido."""
        if message.author.bot or not message.guild or not message.attachments:
            return

        imagem = next(
            (a for a in message.attachments if (a.content_type or "").startswith("image/")),
            None,
        )
        if not imagem:
            return

        pedidos = await database.db_select("loja_pedidos", {
            "canal_ticket_id": str(message.channel.id),
            "status": "aguardando_confirmacao",
        })
        if not pedidos:
            return
        pedido = pedidos[0]

        if str(message.author.id) != str(pedido["user_id"]):
            return  # só o comprador conta como comprovante — staff pode postar o que quiser sem disparar isso
        if pedido.get("comprovante_url"):
            return  # já tem comprovante — não fica reprocessando toda mensagem nova

        await database.db_update("loja_pedidos", {"id": pedido["id"]}, {"comprovante_url": imagem.url})

        config = await database.get_config(str(message.guild.id)) or {}
        view_confirmar = ConfirmarPagamentoView(int(message.channel.id))
        await _logar_ticket(
            message.guild, config, message.channel.id, "📎 Comprovante recebido", cor=cores.INFO,
            nota="Confira o comprovante abaixo e confirme.", view=view_confirmar,
            comprovante_url=imagem.url,
        )
        try:
            await message.reply("✅ Comprovante recebido! Aguarde a confirmação da staff por aqui.")
        except Exception:
            pass

    bot.add_listener(on_message_comprovante, "on_message")

    async def registrar_views_persistentes():
        """Chamado 1x no on_ready do main.py — sem isso, os botões de
        anúncios/tickets antigos param de responder depois de um restart."""
        try:
            produtos = await database.db_select("loja_produtos", {"publicado": True})
            for p in produtos:
                if p.get("mensagem_anuncio_id"):
                    bot.add_view(ComprarView(p["id"]))

            # As views agora são por TICKET (canal), não por pedido — um
            # carrinho com 5 itens tem só 1 canal, então dedupe pelos canais.
            pedidos_aguardando_pagamento = await database.db_select("loja_pedidos", {"status": "aguardando_pagamento"})
            canais_aguardando_pagamento = {p["canal_ticket_id"] for p in pedidos_aguardando_pagamento if p.get("canal_ticket_id")}
            for canal_id in canais_aguardando_pagamento:
                bot.add_view(TicketCompraView(int(canal_id)))

            pedidos_aguardando_confirmacao = await database.db_select("loja_pedidos", {"status": "aguardando_confirmacao"})
            canais_aguardando_confirmacao = {p["canal_ticket_id"] for p in pedidos_aguardando_confirmacao if p.get("canal_ticket_id")}
            for canal_id in canais_aguardando_confirmacao:
                bot.add_view(ConfirmarPagamentoView(int(canal_id)))

            pedidos_entregues = await database.db_select("loja_pedidos", {"status": "entregue"}) or []
            avaliacoes = await database.db_select("loja_avaliacoes", {}) or []
            tickets_avaliados = {a["canal_ticket_id"] for a in avaliacoes if a.get("canal_ticket_id")}
            canais_entregues = {(p["canal_ticket_id"], p["guild_id"]) for p in pedidos_entregues if p.get("canal_ticket_id")}
            avaliacoes_pendentes = 0
            for canal_id, guild_id in canais_entregues:
                if canal_id in tickets_avaliados:
                    continue
                bot.add_view(AvaliacaoView(int(canal_id), int(guild_id)))
                avaliacoes_pendentes += 1

            print(f"🛒 Loja: {len(produtos)} produto(s), "
                  f"{len(canais_aguardando_pagamento) + len(canais_aguardando_confirmacao)} ticket(s) e "
                  f"{avaliacoes_pendentes} pedido(s) de avaliação reidratados.")
        except Exception as e:
            print(f"⚠️ Loja: erro ao reidratar views: {e}")

    bot.loja_publicar_produtos_pendentes = publicar_produtos_pendentes
    bot.loja_expirar_pedidos_pendentes   = expirar_pedidos_pendentes
    bot.loja_atualizar_anuncios_estoque  = atualizar_anuncios_estoque
    bot.loja_registrar_views_persistentes = registrar_views_persistentes
