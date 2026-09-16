import time
import database

# Evita bater no Supabase toda vez que uma mensagem precisa ser traduzida —
# o idioma de um servidor quase nunca muda, então cachear por alguns minutos
# corta boa parte da latência de comandos que chamam t() várias vezes seguidas
# (como a votação do Impostor, que chama t() antes de responder à interação).
_cache_idioma: dict[str, tuple[str, float]] = {}
_CACHE_IDIOMA_TTL = 300  # 5 minutos

TEXTOS = {
    "pt": {
        "idioma_alterado": "✅ Idioma configurado para **Português (Brasil)**!",
        "permissao_negada": "❌ Você não tem permissão para usar este comando.",
        "steam_ja_config": "ℹ️ Este canal já está na lista da Steam.",
        "steam_config_ok": "✅ Canal {mencao} configurado para **Steam**!",
        "steam_buscando": "**Buscando ofertas atuais...** 🚀",
        "epic_ja_config": "ℹ️ Este canal já está na lista da Epic.",
        "epic_config_ok": "✅ Canal {mencao} configurado para **Epic**!",
        "epic_buscando": "🚀 Buscando jogos grátis da Epic...",
        "rank_resetado": "✅ **Ranking foi resetado pelo administrador!**",
        "rank_config_ok": "✅ **Canal de Ranking definido para:** {mencao}",
        "def_ok": "✅ Placar de **{nome}** definido para **{pontos}** pontos!",
        "pts_ok": "✅ Ajustado: **{sinal}{qtd}** pontos para **{nome}**!",
# --- SEÇÃO DE AJUDA ---
        "ajuda_menu_placeholder": "Escolha uma categoria...",
        "ajuda_home_titulo": "📖 Central de Ajuda do Rogerinho",
        "ajuda_home_desc": (
            "E aí! 👋 Eu sou o **Rogerinho**, o bot que veio pra deixar seu servidor "
            "mais divertido — minigames, economia, ranking, promoções e muito mais.\n\n"
            "🕹️ **Use o menu abaixo** e escolhe o que quer explorar!"
        ),
        
        "ajuda_rank_nome": "🏆 Sistema de Ranking",
        "ajuda_rank_valor": "`r!set-ranking` - Define canal do Hall da Fama.\n`/ranking-global` - Top 10 de Roger Coins de todos os servidores.",

        "ajuda_promo_nome": "💰 Promoções",
        "ajuda_promo_valor": "`r!set-steam` - Ofertas da Steam.\n`r!set-epic` - Jogos grátis da Epic.\n`r!set-all` - Configura os dois.",

        "ajuda_economia_nome": "🪙 Economia",
        "ajuda_economia_valor": "`r!perfil` - Veja seu perfil.\n`r!trabalhar` - Ganhe Roger Coins.\n`r!missoes` - Veja suas missões diárias.\n`/ranking-global` - Ranking global de Roger Coins.",
        
        "ajuda_config_nome": "⚙️ Configurações",
        "ajuda_config_valor": "`/status` - Vê o estado atual do bot.\n`/idioma` - Altera a língua do bot.",

        "ajuda_mini_nome": "🎮 Diversão e Minigames",
        "ajuda_mini_valor": (
        "`/iniciar modo:Impostor` - Jogo do Impostor.\n"
        "`/iniciar modo:Termo` - Jogo de palavras.\n"
        "`/iniciar modo:Truco tipo_truco:Paulista formato:1x1` - Truco Paulista 1x1.\n"
        "`/iniciar modo:Truco tipo_truco:Paulista formato:2x2` - Truco Paulista 2x2.\n"
        "`/iniciar modo:Truco tipo_truco:Mineiro formato:1x1` - Truco Mineiro 1x1.\n"
        "`/iniciar modo:Truco tipo_truco:Mineiro formato:2x2` - Truco Mineiro 2x2.\n"
        "`/blackjack` - Jogue Blackjack contra o bot.\n"
        "`r!termo X` - Jogo de palavras (X = nº de letras).\n"
        "`r!forca` - Descubra a palavra antes dos 6 erros.\n"
        "`r!numero` - Adivinhe um número de 1 a 100.\n"
        "`r!ppt pedra|papel|tesoura` - Pedra, papel e tesoura.\n"
        "`r!1d20` ou `r!2d20` - Role dados; o primeiro número é a quantidade e o segundo são os lados.\n"
        "`r!moeda cara|coroa` - Aposte no resultado da moeda.\n"
        "`/termo-ranking` - Ranking global do Termo (todos os servidores)."
        ),

        "ajuda_truco_valor": "Use `/iniciar modo:Truco` para iniciar uma partida. Escolha o tipo e o formato abaixo:",
        "ajuda_truco_paulista_nome": "🂡 Truco Paulista",
        "ajuda_truco_paulista_valor": (
        "• A manilha muda a cada rodada (depende da vira).\n"
        "• Valores: 1 → 3 → 6 → 9 → 12 pontos.\n"
        "• **Mão de 11:** a dupla com 11pts decide se joga ou corre.\n"
        "• **Mão de Ferro:** ambas as duplas com 11pts — joga sem ver as cartas!"
        ),
        "ajuda_truco_mineiro_nome": "🂱 Truco Mineiro",
        "ajuda_truco_mineiro_valor": (
        "• Manilhas fixas: 4♣ > 7♥ > A♠ > 7♦.\n"
        "• Valores: 2 → 4 → 6 → 10 → 12 pontos.\n"
        "• **Mão de 10:** a dupla com 10pts decide se joga ou corre.\n"
        "• **Mão de Ferro:** ambas as duplas com 10pts — joga sem ver as cartas!"
        ),

        "ajuda_premium_titulo": "👑 Rogerinho Pro",
        "ajuda_premium_desc": "Use `/premium` para assinar e desbloquear o potencial máximo!",

        "ajuda_premium_nome": "👑 Rogerinho Pro (Premium)",
        "ajuda_premium_valor": (
        "`/set-pts @nome valor` - Dá ou tira pontos no Hall.\n"
        "`/resetar` - Apaga a pontuação de todos no hall.\n"
        ),
        
        "ajuda_rodape": "Solicitado por {nome}",
        # ----------------------
        "hall_titulo": "🏆 HALL DA FAMA 🏆",
        "hall_desc": "✨ *O pódio de quem mais joga e menos estuda...* ✨\n\nOs 10 primeiros do servidor ficam eternizados aqui embaixo. Bora subir?",
        "hall_rodape": "Rogerinho -- V2.1.0",
        "promo_gratis": "**GRATUITO** 💸",
        "promo_corre": "🚨 **CORRE QUE TÁ DE GRAÇA!**",
        "promo_de": "De:",
        "promo_por": "Por:",
        "promo_fim_titulo": "🚫 Promoção Encerrada/Alterada",
        "promo_fim_desc": "O jogo **{nome}** subiu de preço.\nDe: ~~R$ {p_ant}~~ para **R$ {p_novo}**",
        "epic_jogo_gratis": "🎁 JOGO GRÁTIS NA EPIC: {nome}",
        "epic_ate": "Disponível até:",
        "botao_steam": "🛒 Ver na Steam",
        "botao_epic": "🎮 Baixar na Epic",
        "pontos_minigame": "🏆 **Pontos do Minigame computados!**",
        "join_titulo": "🤖 Opa! Eu sou o Rogerinho!",
        "join_desc": (
            "Acabei de chegar nesse servidor e já tô pronto pra bagunçar (com organização 😌)!\n\n"
            "🎮 Minigames, 🪙 economia, 🏆 ranking, 💰 promoções de jogos e muito mais.\n\n"
            "❓ Use `r!ajuda` pra ver tudo que eu faço."
        ),
        "join_rodape": "Rogerinho — O bot que não estuda mas te ajuda.",
        "turno_jogador": "🎤 **{mencao}**, sua vez de falar! Você tem 15 segundos.",
        "votacao_titulo": "🗳️ Hora de Votar!",
        "votacao_desc": "Quem é o impostor? Selecione alguém abaixo.",
        "dm_erro": "⚠️ Não consegui enviar DM para {mencao}. Abra as DMs!",
        "dm_impostor_titulo": "🕵️ Você é o IMPOSTOR!",
        "dm_impostor_desc": "Você deve enganar a todos!\n\n**📁 Categoria:** {categoria}",
        "dm_inocente_titulo": "👤 Você é INOCENTE",
        "dm_inocente_desc": "Descubra quem é o impostor!\n\n**📌 Palavra Secreta:** {palavra}",
        "dm_inocente_rodape": "Categoria: {categoria}",
        "palavra_era": "📢 A PALAVRA ERA: {palavra}",
        "sem_votos": "📢 A palavra era **{palavra}**! Mas ninguém votou.",
        "tripulantes_venceram": "🎉 Tripulantes venceram!",
        "impostor_escapou": "🎭 O impostor escapou!",
        "empate_titulo": "⚖️ HOUVE UM EMPATE NA VOTAÇÃO!",
        "resumo_votacao_titulo": "🗳️ RESUMO DA VOTAÇÃO",
        "nenhum_voto": "Nenhum voto registrado.",
        "jogo_iniciando": "🔥 Jogo iniciando com {n} jogadores!",
        "jogadores_insuficientes": "❌ Jogadores insuficientes (mínimo 3).",
        "jogo_ja_existe": "❌ Já existe um jogo neste canal!",
        "modo_invalido": "❌ Modo inválido.",
        "lobby_cheio": "❌ Lobby cheio!",
        "ja_no_lobby": "Você já está no lobby!",
        "nao_no_lobby": "Você não está no lobby!",
        "nao_na_partida": "❌ Você não está nesta partida!",
        "auto_voto": "❌ Você não pode votar em si mesmo!",
        "voto_registrado": "✅ Voto registrado!",
        "voto_alterado": "🔄 Voto alterado!",
        "rodape_bot": "Rogerinho — O bot que não estuda mas te ajuda.",
        # Economia
        "trabalhar_sucesso": "💼 Você trabalhou duro e ganhou **{coins} Roger Coins**!",
        "trabalhar_cooldown": "⏳ Você já trabalhou! Volte em **{tempo}**.",
        "coins_ganhas": "🪙 +{coins} Roger Coins pelo minigame!",
        "perfil_titulo": "👤 Perfil de {nome}",
        "perfil_ranking": "🏆 Posição no Ranking",
        "perfil_pontos": "⭐ Pontos",
        "perfil_coins": "🪙 Roger Coins",
        "perfil_partidas": "🎮 Partidas Jogadas",
        "perfil_titulo_campo": "🎖️ Título",
        "perfil_sem_titulo": "Sem título",
        "perfil_rodape": "Rogerinho V2.1.0",
        "loja_titulo": "🏪 Loja do Servidor",
        "loja_vazia": "❌ A loja está vazia! Um admin pode adicionar itens com `/set-loja adicionar`.",
        "loja_compra_ok": "✅ Você comprou **{item}**!",
        "loja_sem_coins": "❌ Você não tem Roger Coins suficientes! Precisa de **{preco}** coins.",
        "loja_item_expirado": "ℹ️ Seu **{item}** expirou.",
        "missoes_titulo": "📋 Suas Missões Diárias",
        "missoes_concluida": "✅ Missão concluída: **{missao}** — +{coins} Roger Coins!",
        "missoes_rodape": "Resetam todo dia à meia-noite",
        "boost_ativo": "⚡ Boost 2x ativo até {hora}!",
        "voz_coins": "🎙️ +{coins} Roger Coins por ficar em voz!",
        # Premium
        "premium_embed_titulo": "👑 Rogerinho Pro",
        "premium_embed_desc": "Eleve seu servidor ao próximo nível.",
        "botao_assinar": "👑 Assinar Rogerinho Pro",
    },
    "en": {
        "idioma_alterado": "✅ Language set to **English**!",
        "permissao_negada": "❌ You don't have permission to use this command.",
        "steam_ja_config": "ℹ️ This channel is already on the Steam list.",
        "steam_config_ok": "✅ Channel {mencao} configured for **Steam**!",
        "steam_buscando": "**Fetching current offers...** 🚀",
        "epic_ja_config": "ℹ️ This channel is already on the Epic list.",
        "epic_config_ok": "✅ Channel {mencao} configured for **Epic**!",
        "epic_buscando": "🚀 Fetching free Epic games...",
        "rank_resetado": "✅ **Ranking has been reset!**",
        "rank_config_ok": "✅ **Ranking Channel set to:** {mencao}",
        "def_ok": "✅ **{nome}**'s score set to **{pontos}** points!",
        "pts_ok": "✅ Adjusted: **{sinal}{qtd}** points for **{nome}**!",

# --- HELP SECTION (EN) ---
        "ajuda_menu_placeholder": "Choose a category...",
        "ajuda_home_titulo": "📖 Rogerinho's Help Center",
        "ajuda_home_desc": (
            "Hey there! 👋 I'm **Rogerinho**, here to make your server way more fun — "
            "minigames, economy, rankings, deal alerts and more.\n\n"
            "🕹️ **Use the menu below** to pick what you want to explore!"
        ),
        
        "ajuda_rank_nome": "🏆 Ranking System",
        "ajuda_rank_valor": "`r!set-ranking` - Set Hall of Fame channel.\n`/ranking-global` - Top 10 Roger Coins across all servers.",

        "ajuda_promo_nome": "💰 Promotions",
        "ajuda_promo_valor": "`r!set-steam` - Steam offers.\n`r!set-epic` - Epic free games.\n`r!set-all` - Configures both.",

        "ajuda_economia_nome": "🪙 Economy",
        "ajuda_economia_valor": "`r!profile` - Check your profile.\n`r!work` - Earn Roger Coins.\n`r!missions` - Check your daily missions.\n`/ranking-global` - Global Roger Coins ranking.",

        "ajuda_config_nome": "⚙️ Settings",
        "ajuda_config_valor": "`/status` - Check bot status.\n`/idioma` - Change bot language.",

        "ajuda_mini_nome": "🎮 Fun and Minigames",
        "ajuda_mini_valor": (
        "`/iniciar mode:Impostor` - Impostor game.\n"
        "`/iniciar mode:Termo` - Word guessing game.\n"
        "`/iniciar mode:Truco tipo_truco:Paulista formato:1x1` - Paulista Truco 1v1.\n"
        "`/iniciar mode:Truco tipo_truco:Paulista formato:2x2` - Paulista Truco 2v2.\n"
        "`/iniciar mode:Truco tipo_truco:Mineiro formato:1x1` - Mineiro Truco 1v1.\n"
        "`/iniciar mode:Truco tipo_truco:Mineiro formato:2x2` - Mineiro Truco 2v2.\n"
        "`/blackjack` - Play Blackjack against the bot.\n"
        "`r!termo X` - Word game (X = number of letters).\n"
        "`r!forca` - Find the word before 6 mistakes.\n"
        "`r!numero` - Guess a number from 1 to 100.\n"
        "`r!ppt rock|paper|scissors` - Rock, paper, scissors.\n"
        "`r!1d20` or `r!2d20` - Roll dice; the first number is the quantity and the second is the sides.\n"
        "`r!moeda heads|tails` - Bet on the coin result.\n"
        "`/termo-ranking` - Global Termo ranking (all servers)."
        ),

        "ajuda_truco_valor": "Use `/iniciar mode:Truco` to start a match. Choose the type and format below:",
        "ajuda_truco_paulista_nome": "🂡 Paulista Truco",
        "ajuda_truco_paulista_valor": (
        "• The wildcard changes every round (depends on the vira card).\n"
        "• Point values: 1 → 3 → 6 → 9 → 12.\n"
        "• **Hand of 11:** the team with 11pts decides to play or fold.\n"
        "• **Iron Hand:** both teams at 11pts — play blind, no truco calls!"
        ),
        "ajuda_truco_mineiro_nome": "🂱 Mineiro Truco",
        "ajuda_truco_mineiro_valor": (
        "• Fixed wildcards: 4♣ > 7♥ > A♠ > 7♦.\n"
        "• Point values: 2 → 4 → 6 → 10 → 12.\n"
        "• **Hand of 10:** the team with 10pts decides to play or fold.\n"
        "• **Iron Hand:** both teams at 10pts — play blind, no truco calls!"
        ),

        "ajuda_premium_titulo": "👑 Rogerinho Pro",
        "ajuda_premium_desc": "Use `/premium` to subscribe and unlock full potential!",

        "premium_embed_titulo": "👑 Become Rogerinho Pro",
        "premium_embed_desc": "Take your server to the next level with:\n• Manual point management\n• Advanced logs\n• Priority support",
        "botao_assinar": "Subscribe Now",

        "ajuda_premium_nome": "👑 Rogerinho Pro (Premium)",
        "ajuda_premium_valor": (
        "`/set-pts @name value` - Give or remove Hall points.\n"
        "`/resetar` - Reset everyone's score in the hall.\n"
        ),
        
        "ajuda_rodape": "Requested by {nome}",
        # --------------------------
        "hall_titulo": "🏆 HALL OF FAME 🏆",
        "hall_desc": "✨ *The podium for those who play the most and study the least...* ✨\n\nThe server's top 10 get immortalized right below. Ready to climb up?",
        "hall_rodape": "Rogerinho -- V2.1.0",
        "promo_gratis": "**FREE** 💸",
        "promo_corre": "🚨 **RUN, IT'S FREE!**",
        "promo_de": "From:",
        "promo_por": "To:",
        "promo_fim_titulo": "🚫 Promotion Ended/Changed",
        "promo_fim_desc": "The game **{nome}** went up in price.\nFrom: ~~R$ {p_ant}~~ to **R$ {p_novo}**",
        "epic_jogo_gratis": "🎁 FREE EPIC GAME: {nome}",
        "epic_ate": "Available until:",
        "botao_steam": "🛒 View on Steam",
        "botao_epic": "🎮 Download on Epic",
        "pontos_minigame": "🏆 **Minigame points computed!**",
        "join_titulo": "🤖 Hey! I'm Rogerinho!",
        "join_desc": (
            "I just landed on this server and I'm ready to stir things up (in an organized way 😌)!\n\n"
            "🎮 Minigames, 🪙 economy, 🏆 rankings, 💰 game deals and much more.\n\n"
            "❓ Use `r!ajuda` to see everything I do."
        ),
        "join_rodape": "Rogerinho — The bot that doesn't study but helps you.",
        "turno_jogador": "🎤 **{mencao}**, your turn! You have 15 seconds.",
        "votacao_titulo": "🗳️ Time to Vote!",
        "votacao_desc": "Who is the impostor? Select someone below.",
        "dm_erro": "⚠️ I couldn't send a DM to {mencao}. Open your DMs!",
        "dm_impostor_titulo": "🕵️ You are the IMPOSTOR!",
        "dm_impostor_desc": "You must fool everyone!\n\n**📁 Category:** {categoria}",
        "dm_inocente_titulo": "👤 You are INNOCENT",
        "dm_inocente_desc": "Find out who the impostor is!\n\n**📌 Secret Word:** {palavra}",
        "dm_inocente_rodape": "Category: {categoria}",
        "palavra_era": "📢 THE WORD WAS: {palavra}",
        "sem_votos": "📢 The word was **{palavra}**! But nobody voted.",
        "tripulantes_venceram": "🎉 Crewmates won!",
        "impostor_escapou": "🎭 The impostor escaped!",
        "empate_titulo": "⚖️ IT'S A TIE!",
        "resumo_votacao_titulo": "🗳️ VOTING SUMMARY",
        "nenhum_voto": "No votes recorded.",
        "jogo_iniciando": "🔥 Game starting with {n} players!",
        "jogadores_insuficientes": "❌ Not enough players (minimum 3).",
        "jogo_ja_existe": "❌ There is already a game in this channel!",
        "modo_invalido": "❌ Invalid mode.",
        "lobby_cheio": "❌ Lobby is full!",
        "ja_no_lobby": "You are already in the lobby!",
        "nao_no_lobby": "You are not in the lobby!",
        "nao_na_partida": "❌ You are not in this match!",
        "auto_voto": "❌ You cannot vote for yourself!",
        "voto_registrado": "✅ Vote registered!",
        "voto_alterado": "🔄 Vote changed!",
        "rodape_bot": "Rogerinho — The bot that doesn't study but helps you.",
        # Economy
        "trabalhar_sucesso": "💼 You worked hard and earned **{coins} Roger Coins**!",
        "trabalhar_cooldown": "⏳ You already worked! Come back in **{tempo}**.",
        "coins_ganhas": "🪙 +{coins} Roger Coins for the minigame!",
        "perfil_titulo": "👤 {nome}'s Profile",
        "perfil_ranking": "🏆 Ranking Position",
        "perfil_pontos": "⭐ Points",
        "perfil_coins": "🪙 Roger Coins",
        "perfil_partidas": "🎮 Games Played",
        "perfil_titulo_campo": "🎖️ Title",
        "perfil_sem_titulo": "No title",
        "perfil_rodape": "Rogerinho V2.1.0",
        "loja_titulo": "🏪 Server Shop",
        "loja_vazia": "❌ The shop is empty! An admin can add items with `/set-loja adicionar`.",
        "loja_compra_ok": "✅ You bought **{item}**!",
        "loja_sem_coins": "❌ Not enough Roger Coins! You need **{preco}** coins.",
        "loja_item_expirado": "ℹ️ Your **{item}** has expired.",
        "missoes_titulo": "📋 Your Daily Missions",
        "missoes_concluida": "✅ Mission complete: **{missao}** — +{coins} Roger Coins!",
        "missoes_rodape": "Resets every day at midnight",
        "boost_ativo": "⚡ 2x Boost active until {hora}!",
        "voz_coins": "🎙️ +{coins} Roger Coins for being in voice!",
    }
}

async def obter_idioma(guild_id):
    guild_id = str(guild_id)
    agora = time.monotonic()

    em_cache = _cache_idioma.get(guild_id)
    if em_cache and (agora - em_cache[1] < _CACHE_IDIOMA_TTL):
        return em_cache[0]

    row = await database.get_config(guild_id)
    idioma = row["idioma"] if row and row.get("idioma") else "pt"
    _cache_idioma[guild_id] = (idioma, agora)
    return idioma

def invalidar_cache_idioma(guild_id):
    """Chamar sempre que o idioma de um servidor for alterado (ex: /idioma),
    senão o cache mantém o idioma antigo por até 5 minutos."""
    _cache_idioma.pop(str(guild_id), None)

async def t(guild_id, chave):
    idioma = await obter_idioma(guild_id)
    return TEXTOS.get(idioma, TEXTOS["pt"]).get(chave, TEXTOS["pt"].get(chave, chave))