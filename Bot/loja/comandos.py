import io
import asyncio
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands, tasks
from discord.ui import View, Button, Modal, TextInput, Select

import database
from loja.pix import gerar_qr_pix_bytes
from loja.db_helpers import (
    buscar_produto, buscar_pedido, estoque_disponivel, buscar_variacoes,
    pedidos_do_ticket, produtos_comprariveis, checar_limite_pessoa,
    validar_cupom, registrar_uso_cupom, buscar_cupom,
)
from logs import logar_evento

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


def montar_embed_produto(produto: dict, estoque_disp, variacoes: list[dict] = None) -> discord.Embed:
    embed = discord.Embed(
        title=produto["nome"],
        description=produto.get("descricao") or "",
        color=0x2ECC71,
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
    if produto.get("imagem_url"):
        embed.set_image(url=produto["imagem_url"])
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


async def _logar_pedido(guild, config, pedido, produto, titulo, cor: int = 0xF59E0B,
                         nota: str = None, view=None, comprovante_url: str = None) -> bool:
    """Manda (ou atualiza) o recibo do pedido no canal de recibos. Cada
    PEDIDO tem no máximo UMA mensagem de recibo — eventos seguintes (avisou
    que pagou, confirmado, etc) editam essa mesma mensagem em vez de mandar
    uma nova, então o canal não enche de recibo repetido do mesmo cliente.
    Se vier `view` (ex: botão de confirmar pagamento), ela é anexada — e um
    botão de link pro canal do ticket sempre é adicionado, pra staff abrir o
    comprovante em 1 clique.
    Retorna True se conseguiu mandar/atualizar (canal configurado e existe),
    False caso contrário — quem chama decide se cai num fallback."""
    canal_id = config.get("loja_canal_pedidos")
    if not canal_id:
        return False
    canal = guild.get_channel(int(canal_id))
    if not canal:
        return False

    user_id = pedido.get("user_id")
    embed = discord.Embed(title=titulo, color=cor)
    embed.add_field(name="Pedido", value=f"#{pedido['id']}", inline=True)
    embed.add_field(name="Produto", value=f"{produto['nome']} x{pedido['quantidade']}" if produto else "—", inline=True)
    embed.add_field(name="Valor", value=_formatar_reais(pedido["valor_total_centavos"]), inline=True)
    embed.add_field(name="Cliente", value=f"<@{user_id}>\n`{user_id}`", inline=True)
    embed.add_field(name="Ticket criado em", value=_timestamp_discord(pedido.get("criado_em")), inline=True)
    if nota:
        embed.add_field(name="Detalhe", value=nota, inline=False)
    if comprovante_url:
        embed.set_image(url=comprovante_url)
    elif pedido.get("comprovante_url"):
        embed.set_image(url=pedido["comprovante_url"])

    view_final = _view_recibo(pedido, view)

    msg_id = pedido.get("mensagem_recibo_id")
    if msg_id:
        try:
            msg = await canal.fetch_message(int(msg_id))
            await msg.edit(embed=embed, view=view_final)
            return True
        except (discord.NotFound, discord.Forbidden):
            pass  # mensagem antiga sumiu — cai no fallback de mandar uma nova
        except Exception as e:
            print(f"⚠️ Loja: erro ao editar recibo do pedido {pedido.get('id')}: {e}")

    try:
        msg = await canal.send(embed=embed, view=view_final)
        await database.db_update("loja_pedidos", {"id": pedido["id"]}, {"mensagem_recibo_id": str(msg.id)})
        pedido["mensagem_recibo_id"] = str(msg.id)  # mantém o dict local coerente
        return True
    except Exception as e:
        print(f"⚠️ Loja: erro ao logar pedido no canal admin: {e}")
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
        msg = await canal.fetch_message(int(produto["mensagem_anuncio_id"]))
    except (discord.NotFound, discord.Forbidden):
        return
    except Exception as e:
        print(f"⚠️ Loja: erro ao buscar mensagem do anúncio (produto {produto_id}): {e}")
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

    @discord.ui.button(label="🛒 Comprar", style=discord.ButtonStyle.success)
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
    pedido_id = resultado[0]["id"]

    desconto_txt = ""
    if cupom_dict:
        desconto_txt = f" (cupom **{cupom_dict['codigo']}** aplicado 🎟️)"

    embed_pedido = discord.Embed(
        title=f"🧾 Pedido #{pedido_id}",
        description=f"**{produto['nome']}** x{quantidade}{desconto_txt}",
        color=0x5865F2,
    )
    embed_pedido.add_field(name="Valor total", value=_formatar_reais(valor_total), inline=True)
    embed_pedido.add_field(name="Expira em", value=f"{TIMEOUT_PAGAMENTO_MINUTOS} minutos", inline=True)

    view_ticket = TicketCompraView(pedido_id)
    chave_pix = config.get("loja_chave_pix")

    if chave_pix:
        try:
            imagem_bytes, payload_texto = gerar_qr_pix_bytes(
                chave_pix,
                config.get("loja_nome_recebedor") or guild.name,
                config.get("loja_cidade_recebedor") or "BR",
                valor_total, txid="***",
            )
            arquivo_qr = discord.File(fp=io.BytesIO(imagem_bytes), filename="pix_qr.png")
            embed_pedido.set_image(url="attachment://pix_qr.png")
            await canal.send(content=interaction.user.mention, embed=embed_pedido, file=arquivo_qr, view=view_ticket)
            await canal.send(f"**Pix Copia e Cola:**\n```{payload_texto}```")
        except Exception as e:
            print(f"⚠️ Loja: erro ao gerar QR Pix: {e}")
            await canal.send(content=interaction.user.mention, embed=embed_pedido, view=view_ticket)
    else:
        await canal.send(
            content=f"{interaction.user.mention}\n⚠️ Chave Pix não configurada — fale com um administrador.",
            embed=embed_pedido, view=view_ticket,
        )

    await interaction.followup.send(f"✅ Pedido criado! Acesse {canal.mention}", ephemeral=True)
    await _logar_pedido(guild, config, resultado[0], produto, "🆕 Novo pedido criado", cor=0xF59E0B)
    await _atualizar_anuncio_estoque(interaction.client, produto["id"])
    await _atualizar_resumo_carrinho(guild, canal)


async def adicionar_item_ao_carrinho(interaction: discord.Interaction, canal: discord.TextChannel, produto: dict,
                                      quantidade: int, valor_total: int, cupom_dict: dict, email):
    """Acrescenta mais um item ao MESMO ticket (carrinho) — em vez de abrir
    um canal novo, só cria mais uma linha de pedido presa ao ticket atual e
    manda um novo Pix com o valor desse item."""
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
    pedido_id = resultado[0]["id"]

    desconto_txt = f" (cupom **{cupom_dict['codigo']}** aplicado 🎟️)" if cupom_dict else ""
    embed_pedido = discord.Embed(
        title=f"➕ Item adicionado — Pedido #{pedido_id}",
        description=f"**{produto['nome']}** x{quantidade}{desconto_txt}",
        color=0x5865F2,
    )
    embed_pedido.add_field(name="Valor desse item", value=_formatar_reais(valor_total), inline=True)

    view_ticket = TicketCompraView(pedido_id)
    chave_pix = config.get("loja_chave_pix")
    if chave_pix:
        try:
            imagem_bytes, payload_texto = gerar_qr_pix_bytes(
                chave_pix,
                config.get("loja_nome_recebedor") or guild.name,
                config.get("loja_cidade_recebedor") or "BR",
                valor_total, txid="***",
            )
            arquivo_qr = discord.File(fp=io.BytesIO(imagem_bytes), filename="pix_qr.png")
            embed_pedido.set_image(url="attachment://pix_qr.png")
            await canal.send(embed=embed_pedido, file=arquivo_qr, view=view_ticket)
            await canal.send(f"**Pix desse item (Copia e Cola):**\n```{payload_texto}```")
        except Exception as e:
            print(f"⚠️ Loja: erro ao gerar QR Pix do item adicional: {e}")
            await canal.send(embed=embed_pedido, view=view_ticket)
    else:
        await canal.send(embed=embed_pedido, view=view_ticket)

    await interaction.followup.send(f"✅ Item adicionado ao seu pedido em {canal.mention}!", ephemeral=True)
    await _logar_pedido(guild, config, resultado[0], produto, "🆕 Item adicionado ao carrinho", cor=0xF59E0B)
    await _atualizar_anuncio_estoque(interaction.client, produto["id"])
    await _atualizar_resumo_carrinho(guild, canal)


async def _atualizar_resumo_carrinho(guild: discord.Guild, canal: discord.TextChannel):
    """Manda (ou edita) UMA única mensagem no topo lógico do ticket com o
    resumo de todos os itens do carrinho e o total geral — só aparece
    quando há mais de 1 item, pra não poluir compras simples."""
    itens = await pedidos_do_ticket(canal.id)
    itens_ativos = [p for p in itens if p["status"] != "cancelado"]
    if len(itens_ativos) < 2:
        return  # compra simples de 1 item — o embed do próprio pedido já basta

    linhas = []
    total = 0
    for p in itens_ativos:
        produto = await buscar_produto(p["produto_id"])
        nome = produto["nome"] if produto else "Produto removido"
        status_label = STATUS_LABELS.get(p["status"], p["status"])
        linhas.append(f"**{nome}** x{p['quantidade']} — {_formatar_reais(p['valor_total_centavos'])} · {status_label}")
        if p["status"] != "expirado":
            total += p["valor_total_centavos"]

    embed = discord.Embed(title="🛍️ Resumo do carrinho", description="\n".join(linhas), color=0x9B59B6)
    embed.add_field(name="Total geral", value=_formatar_reais(total))
    embed.set_footer(text=f"{len(itens_ativos)} item(ns) neste ticket")

    msg_id = next((p.get("mensagem_resumo_id") for p in itens_ativos if p.get("mensagem_resumo_id")), None)
    if msg_id:
        try:
            msg = await canal.fetch_message(int(msg_id))
            await msg.edit(embed=embed)
            return
        except (discord.NotFound, discord.Forbidden):
            pass
        except Exception as e:
            print(f"⚠️ Loja: erro ao editar resumo do carrinho: {e}")

    try:
        msg = await canal.send(embed=embed)
        ids = [p["id"] for p in itens]
        for pid in ids:
            await database.db_update("loja_pedidos", {"id": pid}, {"mensagem_resumo_id": str(msg.id)})
    except Exception as e:
        print(f"⚠️ Loja: erro ao mandar resumo do carrinho: {e}")


# ── View: botões dentro do ticket (Já paguei / Cancelar) — persistente ───────

class TicketCompraView(View):
    def __init__(self, pedido_id: int):
        super().__init__(timeout=None)
        self.pedido_id = pedido_id
        self.ja_paguei_btn.custom_id = f"loja_ja_paguei:{pedido_id}"
        self.adicionar_btn.custom_id = f"loja_add_carrinho:{pedido_id}"
        self.cancelar_btn.custom_id = f"loja_cancelar:{pedido_id}"

    @discord.ui.button(label="✅ Já paguei", style=discord.ButtonStyle.success)
    async def ja_paguei_btn(self, interaction: discord.Interaction, button: Button):
        pedido = await buscar_pedido(self.pedido_id)
        if not pedido or pedido["status"] != "aguardando_pagamento":
            await interaction.response.send_message("Esse pedido não está mais aguardando pagamento.", ephemeral=True)
            return

        config = await database.get_config(str(interaction.guild.id)) or {}
        cargo_staff_id = config.get("loja_cargo_staff")
        mencao_staff = f"<@&{cargo_staff_id}>" if cargo_staff_id else "@staff (nenhum cargo configurado)"

        # Carrinho: marca TODOS os itens desse ticket que ainda estão
        # aguardando pagamento de uma vez só — o comprador não precisa
        # clicar "já paguei" item por item.
        itens_ticket = await pedidos_do_ticket(interaction.channel.id)
        pendentes = [p for p in itens_ticket if p["status"] == "aguardando_pagamento"]
        eh_carrinho = len([p for p in itens_ticket if p["status"] != "cancelado"]) > 1

        enviado_algum = False
        for item in pendentes:
            await database.db_update("loja_pedidos", {"id": item["id"]}, {"status": "aguardando_confirmacao"})
            item["status"] = "aguardando_confirmacao"
            produto_item = await buscar_produto(item["produto_id"])
            if not produto_item:
                continue
            view_confirmar = ConfirmarPagamentoView(item["id"])
            nota = f"{mencao_staff} aguardando o comprovante do comprador."
            if eh_carrinho:
                nota += f" (parte de um carrinho com {len(pendentes)} item(ns) avisado(s) agora)"
            if await _logar_pedido(
                interaction.guild, config, item, produto_item, "💰 Comprador avisou que pagou", cor=0x3B82F6,
                nota=nota, view=view_confirmar,
            ):
                enviado_algum = True

        await _atualizar_resumo_carrinho(interaction.guild, interaction.channel)

        if enviado_algum:
            await interaction.response.send_message(
                "✅ Beleza! Agora **poste aqui neste canal o comprovante do pagamento** "
                "(print ou foto) — assim que chegar, a staff já confirma mais rápido."
            )
        else:
            await interaction.response.send_message(
                f"{mencao_staff} o comprador avisou que já pagou.\n"
                f"📎 **Poste aqui o comprovante do pagamento** pra staff confirmar mais rápido.\n"
                f"-# ⚠️ Configure o canal de recibos no painel pra centralizar isso por lá."
            )

    @discord.ui.button(label="➕ Adicionar produto", style=discord.ButtonStyle.secondary)
    async def adicionar_btn(self, interaction: discord.Interaction, button: Button):
        pedido = await buscar_pedido(self.pedido_id)
        if not pedido or pedido["status"] not in STATUS_ABERTOS:
            await interaction.response.send_message("Esse ticket já foi encerrado.", ephemeral=True)
            return
        if str(interaction.user.id) != pedido["user_id"]:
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

    @discord.ui.button(label="❌ Cancelar", style=discord.ButtonStyle.danger)
    async def cancelar_btn(self, interaction: discord.Interaction, button: Button):
        pedido = await buscar_pedido(self.pedido_id)
        if not pedido or pedido["status"] not in STATUS_ABERTOS:
            await interaction.response.send_message("Esse pedido já foi encerrado.", ephemeral=True)
            return

        config = await database.get_config(str(interaction.guild.id)) or {}
        eh_staff = _eh_staff_da_loja(config, interaction.user)
        if str(interaction.user.id) != pedido["user_id"] and not eh_staff:
            await interaction.response.send_message("Só quem fez o pedido (ou o staff) pode cancelar.", ephemeral=True)
            return

        await database.db_update("loja_pedidos", {"id": self.pedido_id}, {"status": "cancelado"})
        pedido["status"] = "cancelado"

        produto = await buscar_produto(pedido["produto_id"])
        nota = None
        if str(interaction.user.id) != pedido["user_id"]:
            nota = f"Cancelado pela staff: {interaction.user.mention}"
        await _logar_pedido(interaction.guild, config, pedido, produto, "🚫 Pedido cancelado", cor=0xEF4444, nota=nota)
        await _atualizar_anuncio_estoque(interaction.client, pedido["produto_id"])

        # Só fecha o canal se não sobrou nenhum outro item aberto nesse
        # carrinho — senão o comprador perderia o ticket dos outros itens.
        itens_ticket = await pedidos_do_ticket(interaction.channel.id)
        ainda_abertos = [p for p in itens_ticket if p["id"] != self.pedido_id and p["status"] in STATUS_ABERTOS]
        await _atualizar_resumo_carrinho(interaction.guild, interaction.channel)

        if ainda_abertos:
            await interaction.response.send_message("🚫 Esse item foi cancelado. Os outros itens do carrinho continuam abertos.")
        else:
            await interaction.response.send_message("🚫 Pedido cancelado. Esse canal vai fechar em instantes.")
            asyncio.create_task(_fechar_ticket(interaction.channel, delay=10))


# ── View: botão de confirmação (só staff) — persistente ──────────────────────

# ── Avaliação pós-compra (DM pro comprador depois da entrega) ────────────────

def _estrelas(nota: int) -> str:
    return "⭐" * nota + "☆" * (5 - nota)


class AvaliacaoModal(Modal, title="Avaliar sua compra"):
    nota = TextInput(label="Nota (de 1 a 5)", max_length=1, required=True, placeholder="5")
    comentario = TextInput(label="Comentário (opcional)", required=False, max_length=300, style=discord.TextStyle.paragraph)

    def __init__(self, pedido_id: int, produto_id: int, guild_id: int):
        super().__init__()
        self.pedido_id = pedido_id
        self.produto_id = produto_id
        self.guild_id = guild_id

    async def on_submit(self, interaction: discord.Interaction):
        try:
            nota_val = int(self.nota.value.strip())
            if not (1 <= nota_val <= 5):
                raise ValueError
        except ValueError:
            await interaction.response.send_message("❌ A nota precisa ser um número de 1 a 5.", ephemeral=True)
            return

        existente = await database.db_select("loja_avaliacoes", {"pedido_id": self.pedido_id})
        if existente:
            await interaction.response.send_message("Você já avaliou essa compra — valeu! 🙏", ephemeral=True)
            return

        await database.db_insert("loja_avaliacoes", {
            "guild_id": str(self.guild_id),
            "pedido_id": self.pedido_id,
            "produto_id": self.produto_id,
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
                produto = await buscar_produto(self.produto_id)
                if canal:
                    embed = discord.Embed(
                        title=f"{_estrelas(nota_val)}",
                        description=self.comentario.value.strip() if self.comentario.value else None,
                        color=0xF6C042,
                    )
                    embed.add_field(name="Produto", value=produto["nome"] if produto else "—", inline=True)
                    embed.set_footer(text="Avaliação de compra na loja")
                    await canal.send(embed=embed)
        except Exception as e:
            print(f"⚠️ Loja: erro ao publicar avaliação no canal: {e}")


class AvaliacaoView(View):
    def __init__(self, pedido_id: int, produto_id: int, guild_id: int):
        super().__init__(timeout=None)
        self.pedido_id = pedido_id
        self.produto_id = produto_id
        self.guild_id = guild_id
        self.avaliar_btn.custom_id = f"loja_avaliar:{pedido_id}"

    @discord.ui.button(label="⭐ Avaliar essa compra", style=discord.ButtonStyle.primary)
    async def avaliar_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(AvaliacaoModal(self.pedido_id, self.produto_id, self.guild_id))


async def _pedir_avaliacao(membro: discord.Member, pedido: dict, produto: dict):
    """Manda uma DM pro comprador pedindo pra avaliar a compra depois que o
    produto foi entregue. Se a DM estiver fechada, só ignora — não é
    bloqueante pro fluxo de confirmação."""
    if not membro:
        return
    try:
        embed = discord.Embed(
            title="⭐ Como foi sua experiência?",
            description=f"Sua compra de **{produto['nome']}** foi entregue. Conta pra gente como foi:",
            color=0xF6C042,
        )
        await membro.send(embed=embed, view=AvaliacaoView(pedido["id"], pedido["produto_id"], int(pedido["guild_id"])))
    except (discord.Forbidden, discord.HTTPException):
        pass


class ConfirmarPagamentoView(View):
    def __init__(self, pedido_id: int):
        super().__init__(timeout=None)
        self.pedido_id = pedido_id
        self.confirmar_btn.custom_id = f"loja_confirmar:{pedido_id}"

    @discord.ui.button(label="✅ Confirmar pagamento", style=discord.ButtonStyle.success)
    async def confirmar_btn(self, interaction: discord.Interaction, button: Button):
        config = await database.get_config(str(interaction.guild.id)) or {}
        if not _eh_staff_da_loja(config, interaction.user):
            await interaction.response.send_message("❌ Só o staff configurado da loja pode confirmar pagamentos.", ephemeral=True)
            return

        pedido = await buscar_pedido(self.pedido_id)
        if not pedido or pedido["status"] not in STATUS_ABERTOS:
            await interaction.response.send_message("Esse pedido já foi processado.", ephemeral=True)
            return

        await interaction.response.defer()

        produto = await buscar_produto(pedido["produto_id"])
        if not produto:
            await interaction.followup.send("❌ Produto não encontrado (foi removido do catálogo?).")
            return

        if produto.get("estoque") is not None:
            novo_estoque = max(0, produto["estoque"] - pedido["quantidade"])
            await database.db_update("loja_produtos", {"id": produto["id"]}, {"estoque": novo_estoque})

        await database.db_update("loja_pedidos", {"id": self.pedido_id}, {
            "status": "confirmado",
            "confirmado_por": str(interaction.user.id),
            "confirmado_em": datetime.now(timezone.utc).isoformat(),
        })

        if pedido.get("cupom_codigo"):
            cupom = await buscar_cupom(interaction.guild.id, pedido["cupom_codigo"])
            if cupom:
                await registrar_uso_cupom(cupom["id"])

        membro = interaction.guild.get_member(int(pedido["user_id"]))
        resultado_entrega = await _entregar_produto(interaction.guild, membro, produto, pedido)
        await database.db_update("loja_pedidos", {"id": self.pedido_id}, {"status": "entregue"})

        await interaction.followup.send(f"✅ Confirmado! {resultado_entrega}")
        await _logar_pedido(interaction.guild, config, pedido, produto, "✅ Pagamento confirmado", cor=0x22C55E,
                             nota=f"Confirmado por {interaction.user.mention} · {resultado_entrega}")

        # O clique pode ter vindo do canal de recibos (fluxo normal) ou do
        # próprio ticket (fallback sem recibos configurado) — em qualquer
        # caso, quem precisa saber é o comprador, lá no ticket dele.
        ticket_canal = interaction.guild.get_channel(int(pedido["canal_ticket_id"])) if pedido.get("canal_ticket_id") else None
        if ticket_canal and ticket_canal.id != interaction.channel.id:
            try:
                await ticket_canal.send(f"✅ Pagamento confirmado! {resultado_entrega}")
            except Exception:
                pass

        await _pedir_avaliacao(membro, pedido, produto)

        # Só fecha o ticket se não sobrou nenhum outro item aberto nesse
        # mesmo carrinho — senão os outros itens ainda em aberto ficam sem canal.
        canal_ref = ticket_canal or interaction.channel
        if canal_ref:
            itens_ticket = await pedidos_do_ticket(canal_ref.id)
            ainda_abertos = [p for p in itens_ticket if p["id"] != self.pedido_id and p["status"] in STATUS_ABERTOS]
            await _atualizar_resumo_carrinho(interaction.guild, canal_ref)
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
        embed = discord.Embed(title=f"🧾 Seus pedidos em {ctx.guild.name}", color=0x5865F2)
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
                embed = montar_embed_produto(produto, disp, variacoes)
                view = ComprarView(produto["id"])
                try:
                    msg = await canal.send(embed=embed, view=view)
                    await database.db_update("loja_produtos", {"id": produto["id"]}, {"mensagem_anuncio_id": str(msg.id)})
                    bot.add_view(view, message_id=msg.id)
                except discord.Forbidden:
                    print(f"⚠️ Loja: sem permissão pra publicar no canal {canal_id} (guild {produto['guild_id']})")
                    await logar_evento(bot, produto["guild_id"], "❌ Erro ao publicar produto",
                                        f"Sem permissão pra publicar em <#{canal_id}>. Verifique as permissões do bot.")
        except Exception as e:
            print(f"❌ Loja: erro publicar_produtos_pendentes: {e}")

    @tasks.loop(minutes=5)
    async def expirar_pedidos_pendentes():
        try:
            agora = datetime.now(timezone.utc)
            abertos = []
            for status in STATUS_ABERTOS:
                abertos.extend(await database.db_select("loja_pedidos", {"status": status}))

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

                guild = bot.get_guild(int(pedido["guild_id"]))
                if guild:
                    config = await database.get_config(str(guild.id)) or {}
                    produto = await buscar_produto(pedido["produto_id"])
                    await _logar_pedido(guild, config, pedido, produto,
                                         "⏰ Pedido expirado (sem pagamento)", cor=0x64748B)
                    await _atualizar_anuncio_estoque(bot, pedido["produto_id"])

                canal_id = pedido.get("canal_ticket_id")
                if not canal_id:
                    continue
                canal = guild.get_channel(int(canal_id)) if guild else None
                if canal:
                    try:
                        await canal.send("⏰ Esse pedido expirou por falta de pagamento. Esse canal vai fechar agora.")
                    except Exception:
                        pass
                    asyncio.create_task(_fechar_ticket(canal, delay=10))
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
        pedido["comprovante_url"] = imagem.url

        config = await database.get_config(str(message.guild.id)) or {}
        produto = await buscar_produto(pedido["produto_id"])
        if produto:
            view_confirmar = ConfirmarPagamentoView(pedido["id"])
            await _logar_pedido(
                message.guild, config, pedido, produto, "📎 Comprovante recebido", cor=0x3B82F6,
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

            pedidos_aguardando_pagamento = await database.db_select("loja_pedidos", {"status": "aguardando_pagamento"})
            for pedido in pedidos_aguardando_pagamento:
                bot.add_view(TicketCompraView(pedido["id"]))

            pedidos_aguardando_confirmacao = await database.db_select("loja_pedidos", {"status": "aguardando_confirmacao"})
            for pedido in pedidos_aguardando_confirmacao:
                bot.add_view(ConfirmarPagamentoView(pedido["id"]))

            pedidos_entregues = await database.db_select("loja_pedidos", {"status": "entregue"}) or []
            avaliacoes = await database.db_select("loja_avaliacoes", {}) or []
            ids_avaliados = {a["pedido_id"] for a in avaliacoes}
            avaliacoes_pendentes = 0
            for pedido in pedidos_entregues:
                if pedido["id"] in ids_avaliados:
                    continue
                bot.add_view(AvaliacaoView(pedido["id"], pedido["produto_id"], int(pedido["guild_id"])))
                avaliacoes_pendentes += 1

            print(f"🛒 Loja: {len(produtos)} produto(s), "
                  f"{len(pedidos_aguardando_pagamento) + len(pedidos_aguardando_confirmacao)} ticket(s) e "
                  f"{avaliacoes_pendentes} pedido(s) de avaliação reidratados.")
        except Exception as e:
            print(f"⚠️ Loja: erro ao reidratar views: {e}")

    bot.loja_publicar_produtos_pendentes = publicar_produtos_pendentes
    bot.loja_expirar_pedidos_pendentes   = expirar_pedidos_pendentes
    bot.loja_atualizar_anuncios_estoque  = atualizar_anuncios_estoque
    bot.loja_registrar_views_persistentes = registrar_views_persistentes
