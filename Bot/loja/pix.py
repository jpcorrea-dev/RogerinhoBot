import re
import io
import unicodedata
import qrcode


def _crc16_ccitt_false(payload: str) -> str:
    crc = 0xFFFF
    poly = 0x1021
    for b in payload.encode("utf-8"):
        crc ^= (b << 8)
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _campo(id_campo: str, valor: str) -> str:
    return f"{id_campo}{len(valor):02d}{valor}"


def _limpar_ascii(txt: str, tamanho_max: int) -> str:
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode("ascii")
    txt = re.sub(r"[^A-Za-z0-9 ]", "", txt)
    return txt[:tamanho_max].strip() or "NA"


_RE_CHAVE_ALEATORIA = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _normalizar_chave(chave: str) -> str:
    if not chave:
        return chave
    if "@" in chave:
        chave = chave.replace(".", "")
    if not _RE_CHAVE_ALEATORIA.match(chave):
        chave = chave.replace("-", "")
    return chave


def gerar_payload_pix(chave: str, nome_recebedor: str, cidade_recebedor: str,
                       valor_centavos: int, txid: str = None) -> str:
    chave_fmt  = _normalizar_chave(chave)
    nome_fmt   = _limpar_ascii(nome_recebedor, 25)
    cidade_fmt = _limpar_ascii(cidade_recebedor, 15)
    txid_fmt   = re.sub(r"[^A-Za-z0-9]", "", txid or "")[:25] or "***"
    valor_fmt  = f"{valor_centavos / 100:.2f}"

    merchant_account = _campo("00", "br.gov.bcb.pix") + _campo("01", chave_fmt)
    additional_data   = _campo("05", txid_fmt)

    payload_sem_crc = (
    )
    return payload_sem_crc + _crc16_ccitt_false(payload_sem_crc)


def gerar_qr_pix_bytes(chave: str, nome_recebedor: str, cidade_recebedor: str,
                        valor_centavos: int, txid: str = None) -> tuple[bytes, str]:
    payload = gerar_payload_pix(chave, nome_recebedor, cidade_recebedor, valor_centavos, txid)

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue(), payload
