import time
import database

async def verificar_premium(guild_id: str) -> bool:
    """Retorna True se o servidor tem premium ativo."""
    try:
        rows = await database.db_select("premium", {"guild_id": str(guild_id)})
        if not rows:
            return False
        row = rows[0]
        return bool(row.get("ativo")) and int(row.get("expira_em", 0)) > int(time.time())
    except Exception:
        return False

async def ativar_premium(guild_id: str, dias: int = 30):
    """Ativa premium para um servidor."""
    expira = int(time.time()) + dias * 86400
    await database.db_insert("premium", {
        "guild_id":  str(guild_id),
        "ativo":     True,
        "expira_em": expira,
        "plano":     "mensal"
    }, upsert=True)

async def desativar_premium(guild_id: str):
    """Desativa premium de um servidor."""
    await database.db_update("premium",
        {"guild_id": str(guild_id)},
        {"ativo": False, "expira_em": 0}
    )
