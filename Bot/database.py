import aiohttp
import os

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def _headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

# Pool fake para compatibilidade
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
    """Evita despejar uma página inteira (ex: erro HTML do Cloudflare) no log —
    guarda só o começo, o suficiente pra diagnosticar sem poluir."""
    texto = texto.strip().replace("\n", " ")
    if len(texto) > limite:
        return texto[:limite] + f"... (+{len(texto) - limite} caracteres cortados)"
    return texto

# ── CRUD ──────────────────────────────────────────────────────────────────────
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
        if resp.status not in (200, 201, 206):
            print(f"❌ Supabase SELECT erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
            return []
        return await resp.json()

async def db_insert(tabela, dados: dict, upsert=False):
    session = await get_session()
    extra = {"Prefer": "resolution=merge-duplicates,return=representation"} if upsert else {}
    async with session.post(f"{SUPABASE_URL}/rest/v1/{tabela}", json=dados, headers=extra) as resp:
        if resp.status not in (200, 201):
            print(f"❌ Supabase INSERT erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
            return []
        return await resp.json()

async def db_update(tabela, filtros: dict, dados: dict):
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
    session = await get_session()
    params = {k: f"eq.{v}" for k, v in filtros.items()}
    async with session.delete(f"{SUPABASE_URL}/rest/v1/{tabela}", params=params) as resp:
        if resp.status not in (200, 204):
            print(f"❌ Supabase DELETE erro {resp.status} em '{tabela}': {_resumir_erro(await resp.text())}")
        return resp.status

# ── Helpers gerais ─────────────────────────────────────────────────────────────
async def get_config(guild_id: str):
    rows = await db_select("config_canais", {"guild_id": guild_id})
    return rows[0] if rows else None

async def get_ranking_row(user_id: str, guild_id: str):
    rows = await db_select("ranking", {"user_id": user_id, "id_servidor": guild_id})
    return rows[0] if rows else None

async def get_missoes(user_id: str, guild_id: str):
    rows = await db_select("missoes_progresso", {"user_id": user_id, "guild_id": guild_id})
    return rows[0] if rows else None

# ── Helpers carteira_global (moeda global por usuário) ────────────────────────
async def get_carteira_global(user_id: str):
    """Retorna a carteira global do usuário ou None se não existir."""
    rows = await db_select("carteira_global", {"user_id": user_id})
    return rows[0] if rows else None

# ── Helpers perfil_servidor (dados por servidor: título, boost) ───────────────
async def get_perfil_servidor(user_id: str, guild_id: str):
    """Retorna o perfil do usuário neste servidor ou None se não existir."""
    rows = await db_select("perfil_servidor", {"user_id": user_id, "guild_id": guild_id})
    return rows[0] if rows else None

async def init_db():
    print("✅ Supabase REST API configurado!")
    print(f"   URL: {SUPABASE_URL}")