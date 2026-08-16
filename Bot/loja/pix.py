"""
Geração de QR code Pix (padrão BR Code do Banco Central) — 100% offline, sem
gateway de pagamento e sem precisar de CNPJ. Funciona com qualquer chave Pix
(CPF, CNPJ, e-mail, telefone ou chave aleatória).

IMPORTANTE: isso NÃO valida pagamento sozinho. É só uma camada de conveniência
que preenche o valor/chave automaticamente no app do banco de quem paga — a
confirmação de que o Pix caiu de verdade continua manual (o ADM confere no
próprio extrato e confirma no ticket). Ver decisão de arquitetura da loja.

Implementação testada contra:
- Vetor de teste oficial do CRC16/CCITT-FALSE ("123456789" -> 0x29B1)
- Round-trip completo: payload -> imagem QR -> decodificada -> payload idêntico
"""
import re
import io
import unicodedata
import qrcode


def _crc16_ccitt_false(payload: str) -> str:
    """CRC16/CCITT-FALSE (polinômio 0x1021, valor inicial 0xFFFF) — é o
    checksum exigido pelo padrão BR Code do Pix."""
    crc = 0xFFFF
    poly = 0x1021
    for b in payload.encode("utf-8"):
        crc ^= (b << 8)
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _campo(id_campo: str, valor: str) -> str:
    """Codifica um campo TLV: ID (2) + tamanho (2, zero-padded) + valor."""
    return f"{id_campo}{len(valor):02d}{valor}"


def _limpar_ascii(txt: str, tamanho_max: int) -> str:
    """O Pix exige texto ASCII puro (sem acento) nesses campos. Remove
    acentuação e caracteres especiais, corta no tamanho máximo permitido."""
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode("ascii")
    txt = re.sub(r"[^A-Za-z0-9 ]", "", txt)
    return txt[:tamanho_max].strip() or "NA"


_RE_CHAVE_ALEATORIA = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _normalizar_chave(chave: str) -> str:
    """Rede de segurança contra chave mal formatada: remove espaço, parênteses
    e ponto — que não fazem parte de NENHUM tipo de chave Pix e quebram a
    leitura no app do banco (ex: '+55 (35) 99966-8465' -> '+5535999668465').
    O hífen só é preservado quando a chave já bate certinho com o formato
    UUID da chave aleatória (8-4-4-4-12) — em telefone/CPF/CNPJ digitado com
    traço, o traço também é removido. O dashboard já deve mandar isso
    formatado certo; isso aqui é só a última linha de defesa."""
    if not chave:
        return chave
    chave = re.sub(r"[\s()/]", "", chave)  # espaço/parênteses/barra nunca fazem parte de chave nenhuma
    if "@" in chave:
        return chave  # e-mail — o ponto faz parte do domínio, não mexe mais nada
    chave = chave.replace(".", "")
    if not _RE_CHAVE_ALEATORIA.match(chave):
        chave = chave.replace("-", "")
    return chave


def gerar_payload_pix(chave: str, nome_recebedor: str, cidade_recebedor: str,
                       valor_centavos: int, txid: str = None) -> str:
    """Monta o payload Pix Copia-e-Cola (BR Code) com valor fixo.

    - chave: chave Pix do recebedor (CPF, CNPJ, e-mail, telefone ou aleatória)
    - nome_recebedor: até 25 caracteres (é truncado automaticamente)
    - cidade_recebedor: até 15 caracteres (é truncado automaticamente)
    - valor_centavos: valor exato a cobrar, em centavos (evita erro de float)
    - txid: referência opcional (ex: id do pedido) — até 25 caracteres alfanuméricos
    """
    chave_fmt  = _normalizar_chave(chave)
    nome_fmt   = _limpar_ascii(nome_recebedor, 25)
    cidade_fmt = _limpar_ascii(cidade_recebedor, 15)
    txid_fmt   = re.sub(r"[^A-Za-z0-9]", "", txid or "")[:25] or "***"
    valor_fmt  = f"{valor_centavos / 100:.2f}"

    merchant_account = _campo("00", "br.gov.bcb.pix") + _campo("01", chave_fmt)
    additional_data   = _campo("05", txid_fmt)

    payload_sem_crc = (
        _campo("00", "01")              # Payload Format Indicator
        + _campo("01", "11")            # Static QR
        + _campo("26", merchant_account)  # Merchant Account Info (Pix)
        + _campo("52", "0000")          # Merchant Category Code (genérico)
        + _campo("53", "986")           # Moeda: Real (BRL)
        + _campo("54", valor_fmt)       # Valor da cobrança
        + _campo("58", "BR")            # País
        + _campo("59", nome_fmt)        # Nome do recebedor
        + _campo("60", cidade_fmt)      # Cidade do recebedor
        + _campo("62", additional_data)  # txid (referência do pedido)
        + "6304"                        # Prefixo do CRC (id 63 + tamanho fixo 04)
    )
    return payload_sem_crc + _crc16_ccitt_false(payload_sem_crc)


def gerar_qr_pix_bytes(chave: str, nome_recebedor: str, cidade_recebedor: str,
                        valor_centavos: int, txid: str = None) -> tuple[bytes, str]:
    """Gera a imagem do QR (PNG, bytes) + o texto copia-e-cola.
    Retorna (imagem_png_bytes, payload_copia_e_cola)."""
    payload = gerar_payload_pix(chave, nome_recebedor, cidade_recebedor, valor_centavos, txid)

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue(), payload
