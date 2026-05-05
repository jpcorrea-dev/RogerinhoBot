import aiohttp
import os

SUPABASE_URL = os.getenv("SUPABASE_URL")   # https://xxx.supabase.co
SUPABASE_KEY = os.getenv("SUPABASE_KEY")   # anon key

def headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

# ── Pool fake para manter compatibilidade com o código existente ──────────────
class Pool:
    async def fetchrow(self, query, *args):
        raise NotImplementedError("Use as funções REST diretamente")
    async def fetch(self, query, *args):
        raise NotImplementedError("Use as funções REST diretamente")
    async def execute(self, query, *args):
        raise NotImplementedError("Use as funções REST diretamente")
    async def fetchval(self, query, *args):
        raise NotImplementedError("Use as funções REST diretamente")

pool = Pool()

# ── Session global ────────────────────────────────────────────────────────────
_session: aiohttp.ClientSession = None

async def get_session():
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(headers=headers())
    return _session

# ── CRUD genérico ─────────────────────────────────────────────────────────────
async def db_select(tabela, filtros: dict = None, limit: int = None, order: str = None):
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
        return await resp.json()

async def db_insert(tabela, dados: dict, upsert=False):
    session = await get_session()
    h = {"Prefer": "resolution=merge-duplicates,return=representation"} if upsert else {}
    async with session.post(f"{SUPABASE_URL}/rest/v1/{tabela}", json=dados, headers=h) as resp:
        return await resp.json()

async def db_update(tabela, filtros: dict, dados: dict):
    session = await get_session()
    params = {k: f"eq.{v}" for k, v in filtros.items()}
    async with session.patch(f"{SUPABASE_URL}/rest/v1/{tabela}", json=dados, params=params) as resp:
        return await resp.json()

async def db_delete(tabela, filtros: dict):
    session = await get_session()
    params = {k: f"eq.{v}" for k, v in filtros.items()}
    async with session.delete(f"{SUPABASE_URL}/rest/v1/{tabela}", params=params) as resp:
        return resp.status

# ── Helpers específicos ───────────────────────────────────────────────────────
async def get_config(guild_id: str):
    rows = await db_select("config_canais", {"guild_id": guild_id})
    return rows[0] if rows else None

async def get_ranking_row(user_id: str, guild_id: str):
    rows = await db_select("ranking", {"user_id": user_id, "id_servidor": guild_id})
    return rows[0] if rows else None

async def get_carteira(user_id: str, guild_id: str):
    rows = await db_select("carteira", {"user_id": user_id, "guild_id": guild_id})
    return rows[0] if rows else None

async def get_missoes(user_id: str, guild_id: str):
    rows = await db_select("missoes_progresso", {"user_id": user_id, "guild_id": guild_id})
    return rows[0] if rows else None

async def init_db():
    print("✅ Supabase REST API configurado!")
    print(f"   URL: {SUPABASE_URL}")
