import aiohttp
import os

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY") or ""


def _supabase_ready() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _headers():
    if not _supabase_ready():
        raise RuntimeError("Supabase não configurado: defina SUPABASE_URL e SUPABASE_KEY.")
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

class Pool:
    async def fetchrow(self, *a): raise NotImplementedError
    async def fetch(self, *a):    raise NotImplementedError
    async def execute(self, *a):  raise NotImplementedError
    async def fetchval(self, *a): raise NotImplementedError

pool = Pool()

_session: aiohttp.ClientSession = None

async def get_session():
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(headers=_headers())
    return _session

def _resumir_erro(texto: str, limite: int = 300) -> str:
    texto = texto.strip().replace("\n", " ")
    if len(texto) > limite:
        return texto[:limite] + f"... (+{len(texto) - limite} caracteres cortados)"
    return texto

async def db_select(tabela, filtros: dict = None, limit: int = None, order: str = None):
    if not _supabase_ready():
        print("⚠️ Supabase não configurado; ignorando SELECT em tabela '%s'.", tabela)
        return []
    session = await get_session()
    params = {}
    if filtros:
        for k, v in filtros.items():
            params[k] = f"eq.{v}"
    if limit:
        params["limit"] = limit
    if order:
        params["order"] = order
    async with session.get(f"{SUPABASE_URL}/rest/v1/{tabela}", params=params) as resp:
        if resp.status not in (200, 201, 206):
            print(f"❌ Supabase SELECT erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
            return []
        return await resp.json()

async def db_insert(tabela, dados: dict, upsert=False):
    if not _supabase_ready():
        print("⚠️ Supabase não configurado; ignorando INSERT em tabela '%s'.", tabela)
        return []
    session = await get_session()
    extra = {"Prefer": "resolution=merge-duplicates,return=representation"} if upsert else {}
    async with session.post(f"{SUPABASE_URL}/rest/v1/{tabela}", json=dados, headers=extra) as resp:
        if resp.status not in (200, 201):
            print(f"❌ Supabase INSERT erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
            return []
        return await resp.json()

async def db_update(tabela, filtros: dict, dados: dict):
    if not _supabase_ready():
        print("⚠️ Supabase não configurado; ignorando UPDATE em tabela '%s'.", tabela)
        return []
    session = await get_session()
    params = {k: f"eq.{v}" for k, v in filtros.items()}
    async with session.patch(f"{SUPABASE_URL}/rest/v1/{tabela}", json=dados, params=params) as resp:
        if resp.status not in (200, 204):
            print(f"❌ Supabase UPDATE erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
            return []
        if resp.status == 204:
            return []
        return await resp.json()

async def db_delete(tabela, filtros: dict):
    if not _supabase_ready():
        print("⚠️ Supabase não configurado; ignorando DELETE em tabela '%s'.", tabela)
        return 0
    session = await get_session()
    params = {k: f"eq.{v}" for k, v in filtros.items()}
    async with session.delete(f"{SUPABASE_URL}/rest/v1/{tabela}", params=params) as resp:
        if resp.status not in (200, 204):
            print(f"❌ Supabase DELETE erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
        return resp.status

async def get_config(guild_id: str):
    rows = await db_select("config_canais", {"guild_id": guild_id})
    return rows[0] if rows else None

async def get_ranking_row(user_id: str, guild_id: str):
    rows = await db_select("ranking", {"user_id": user_id, "id_servidor": guild_id})
    return rows[0] if rows else None

async def get_missoes(user_id: str, guild_id: str):
    rows = await db_select("missoes_progresso", {"user_id": user_id, "guild_id": guild_id})
    return rows[0] if rows else None

async def get_carteira_global(user_id: str):
    rows = await db_select("carteira_global", {"user_id": user_id})
    return rows[0] if rows else None

async def get_perfil_servidor(user_id: str, guild_id: str):
    rows = await db_select("perfil_servidor", {"user_id": user_id, "guild_id": guild_id})
    return rows[0] if rows else None

async def init_db():
    print("✅ Supabase REST API configurado!")
    print(f"   URL: {SUPABASE_URL}")