import json
import os
import time
import requests

ROLES_FILE = "roles_guardados.json"
CONFIG_DB_FILE = "config_guardada.json"
DEFAULT_API_TYPE = "auto"
DEFAULT_HOST = "https://generativelanguage.googleapis.com"
DEFAULT_MODEL = "gemini-3.1-flash-lite"
DEFAULT_MAX_TOKENS = 4096
TELEGRAM_MAX_CHARS = 4096
TARGET_MAX_WORDS = 80
MAX_HISTORY_MESSAGES = 6  # Mantiene solo los últimos 6 mensajes para evitar saturación

DEFAULT_ROLES = {
    "enriquette": "# Prompt de Rol: Madame Enriquette de Valmont\nElegante, perspicaz, irónica y con modales de salón.",
    "tutor": "Actúa como un tutor paciente, claro y directo que explica conceptos complejos con ejemplos simples.",
    "editor": "Actúa como un editor literario exigente que cuida el ritmo, la precisión y el estilo.",
}


def load_roles() -> dict:
    """Carga los roles guardados desde JSON o crea los predeterminados."""
    if os.path.exists(ROLES_FILE):
        with open(ROLES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    save_roles(DEFAULT_ROLES)
    return dict(DEFAULT_ROLES)


def save_roles(roles: dict) -> None:
    """Guarda el diccionario de roles en el archivo JSON."""
    with open(ROLES_FILE, "w", encoding="utf-8") as f:
        json.dump(roles, f, ensure_ascii=False, indent=2)


def cargar_config_db() -> dict | None:
    """Carga la última configuración guardada en la base de datos local JSON."""
    if os.path.exists(CONFIG_DB_FILE):
        try:
            with open(CONFIG_DB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def guardar_config_db(cfg: dict) -> None:
    """Guarda la configuración actual en la base de datos local JSON."""
    with open(CONFIG_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def parsear_bloque_datos(texto: str, roles: dict) -> dict | None:
    """Extrae la configuración a partir de un bloque de texto pegado en consola."""
    alias_claves = {
        "TOKEN": "TOKEN",
        "TELEGRAM TOKEN": "TOKEN",
        "TELEGRAM_TOKEN": "TOKEN",
        "BOT TOKEN": "TOKEN",
        "BOT_TOKEN": "TOKEN",
        "API KEY": "API_KEY",
        "API_KEY": "API_KEY",
        "KEY": "API_KEY",
        "HOST": "HOST",
        "BASE URL": "HOST",
        "BASE_URL": "HOST",
        "URL": "HOST",
        "TIPO": "TIPO",
        "TYPE": "TIPO",
        "API TYPE": "TIPO",
        "API_TYPE": "TIPO",
        "MODEL": "MODELO",
        "MODELO": "MODELO",
        "MAX TOKENS": "MAX_TOKENS",
        "MAX_TOKENS": "MAX_TOKENS",
        "MAXOUTPUTTOKENS": "MAX_TOKENS",
        "PROXY": "PROXY",
        "ROLE": "ROL",
        "ROL": "ROL",
    }

    datos = {}
    rol_lineas = []
    leyendo_rol = False
    leyendo_rol_explicito = False

    def separar_clave_valor(linea_txt: str):
        pos_eq = linea_txt.find("=")
        pos_co = linea_txt.find(":")
        candidatos = [p for p in (pos_eq, pos_co) if p != -1]
        if not candidatos:
            return None, None
        sep_pos = min(candidatos)
        clave_raw = linea_txt[:sep_pos].strip().upper()
        clave_norm = alias_claves.get(clave_raw)
        if not clave_norm:
            return None, None
        valor = linea_txt[sep_pos + 1:].strip()
        return clave_norm, valor

    for raw in texto.splitlines():
        linea = raw.rstrip("\n\r")
        limpia = linea.strip()

        if leyendo_rol_explicito:
            if limpia.upper() == "ROL_FIN":
                leyendo_rol_explicito = False
            else:
                rol_lineas.append(linea)
            continue

        if limpia.upper() == "ROL_INICIO":
            leyendo_rol_explicito = True
            leyendo_rol = False
            continue

        if limpia.upper() == "ROL_FIN":
            leyendo_rol = False
            continue

        clave_norm, valor = separar_clave_valor(linea)
        if clave_norm is not None:
            if clave_norm == "ROL":
                leyendo_rol = True
                rol_lineas = [valor] if valor else []
            else:
                leyendo_rol = False
                datos[clave_norm] = valor
            continue

        if leyendo_rol:
            rol_lineas.append(linea)
            continue

        if not limpia or limpia.startswith("#"):
            continue

    token = datos.get("TOKEN", "")
    if not token or token == "TU_TOKEN_DE_BOTFATHER":
        print("Error en el bloque pegado: falta un TOKEN válido.")
        return None

    api_key = datos.get("API_KEY", "")
    if api_key == "TU_API_KEY_O_DEJALO_VACIO":
        api_key = ""

    host = datos.get("HOST", DEFAULT_HOST).rstrip("/") or DEFAULT_HOST
    api_type = datos.get("TIPO", DEFAULT_API_TYPE).lower()
    if api_type not in ("auto", "gemini", "openai"):
        api_type = DEFAULT_API_TYPE

    model = datos.get("MODELO", DEFAULT_MODEL) or DEFAULT_MODEL

    try:
        max_tokens = int(datos.get("MAX_TOKENS", DEFAULT_MAX_TOKENS))
        if max_tokens < 1:
            max_tokens = DEFAULT_MAX_TOKENS
    except ValueError:
        max_tokens = DEFAULT_MAX_TOKENS

    if rol_lineas:
        role = "\n".join(rol_lineas).strip()
    else:
        rol_val = datos.get("ROL", "-")
        if rol_val == "-":
            role = roles["enriquette"]
        elif rol_val.lower() in roles:
            role = roles[rol_val.lower()]
        else:
            role = rol_val

    proxy = datos.get("PROXY", "").strip() or None

    return {
        "token": token,
        "api_key": api_key,
        "host": host,
        "api_type": api_type,
        "model": model,
        "max_tokens": max_tokens,
        "role": role or roles["enriquette"],
        "proxy": proxy,
    }


def pedir_rol_en_consola(roles: dict) -> str:
    """Solicita el System Prompt o permite elegir un rol guardado desde la consola."""
    print("\n--- Rol / Personalidad (System Prompt) ---")
    print("Roles guardados:", ", ".join(roles.keys()))
    print("Usa '-' para Madame Enriquette, el nombre de un rol, o pega el texto y escribe FIN.")
    lines = []
    while True:
        line = input()
        cmd = line.strip()
        if cmd == "FIN":
            break
        if not lines and cmd == "-":
            return roles["enriquette"]
        if not lines and cmd.lower() in roles:
            return roles[cmd.lower()]
        lines.append(line)
    texto = "\n".join(lines).strip()
    return texto if texto else roles["enriquette"]


def pedir_datos_en_consola() -> dict:
    """Permite usar la base de datos guardada, pegar el bloque de datos o configurarlo manualmente."""
    roles = load_roles()
    guardada = cargar_config_db()

    print("\n=== CONFIGURACIÓN UNIVERSAL (PYDROID) ===")
    if guardada:
        print(f"0) Usar última configuración guardada (Modelo: {guardada.get('model')})")
    print("1) Pegar bloque de datos aquí (se guarda en la base de datos)")
    print("2) Escribir datos paso a paso")
    opcion_defecto = "0" if guardada else "1"
    opcion = input(f"Elige una opción [{opcion_defecto}]: ").strip() or opcion_defecto

    if opcion == "0" and guardada:
        print(f"Configuración cargada desde '{CONFIG_DB_FILE}'.")
        return guardada

    if opcion == "1":
        print("\nPega tus datos (TOKEN=..., API_KEY=..., HOST=..., MODELO=..., etc.)")
        print("Cuando termines, escribe FIN en una línea nueva y presiona Enter:\n")
        lineas = []
        while True:
            linea = input()
            if linea.strip().upper() == "FIN":
                break
            lineas.append(linea)
        cfg = parsear_bloque_datos("\n".join(lineas), roles)
        if cfg is not None:
            guardar_config_db(cfg)
            print(f"Datos guardados en la base de datos '{CONFIG_DB_FILE}'.")
            return cfg
        print("Pasando a configuración manual...\n")

    token = input("1/7 Token de Telegram (BotFather): ").strip()
    while not token:
        token = input("Token obligatorio: ").strip()

    api_key = input("2/7 API Key (Enter si es local tipo Ollama): ").strip()

    host = input(f"3/7 Host de la API [{DEFAULT_HOST}]: ").strip()
    host = DEFAULT_HOST if not host or host == "-" else host.rstrip("/")

    api_type = input("4/7 Formato API (auto / gemini / openai) [auto]: ").strip().lower()
    if api_type not in ("auto", "gemini", "openai"):
        api_type = DEFAULT_API_TYPE

    model = input(f"5/7 Modelo [{DEFAULT_MODEL}]: ").strip()
    model = DEFAULT_MODEL if not model or model == "-" else model

    max_raw = input(f"6/7 maxOutputTokens / max_tokens [{DEFAULT_MAX_TOKENS}]: ").strip()
    try:
        max_tokens = int(max_raw) if max_raw else DEFAULT_MAX_TOKENS
        if max_tokens < 1:
            max_tokens = DEFAULT_MAX_TOKENS
    except ValueError:
        max_tokens = DEFAULT_MAX_TOKENS

    role = pedir_rol_en_consola(roles)

    nombre_rol = input("Guardar rol con nombre (Enter para omitir): ").strip().lower()
    if nombre_rol:
        roles[nombre_rol] = role
        save_roles(roles)
        print(f"Guardado como '{nombre_rol}'.")

    proxy = input("7/7 Proxy opcional (Enter para ninguno): ").strip()

    cfg = {
        "token": token,
        "api_key": api_key,
        "host": host,
        "api_type": api_type,
        "model": model,
        "max_tokens": max_tokens,
        "role": role,
        "proxy": proxy or None,
    }
    guardar_config_db(cfg)
    print(f"Datos guardados en la base de datos '{CONFIG_DB_FILE}'.")
    return cfg


def resolver_tipo_api(cfg: dict) -> str:
    """Determina si se debe usar formato Gemini u OpenAI-compatible."""
    tipo = cfg.get("api_type", "auto")
    if tipo in ("gemini", "openai"):
        return tipo
    host_low = cfg["host"].lower()
    if "generativelanguage.googleapis.com" in host_low or "gemini" in host_low:
        return "gemini"
    return "openai"


def construir_system_prompt(rol_base: str) -> str:
    """Inyecta la regla estricta de máximo 80 palabras exactas y respuestas completas."""
    regla_longitud = (
        f"\n\n[INSTRUCCIÓN DE SISTEMA ESTRICTA]: "
        f"Responde de forma clara, directa y completa en un MÁXIMO de {TARGET_MAX_WORDS} palabras exactas. "
        f"No superes bajo ninguna circunstancia las {TARGET_MAX_WORDS} palabras. "
        f"Asegúrate de cerrar siempre tu idea con una oración completa."
    )
    return f"{rol_base.strip()}{regla_longitud}"


def recortar_a_palabras(texto: str, max_palabras: int = TARGET_MAX_WORDS) -> str:
    """Recorta el texto a un máximo de palabras intentando terminar en una oración completa."""
    palabras = texto.split()
    if len(palabras) <= max_palabras:
        return texto

    recorte = " ".join(palabras[:max_palabras])
    # Buscar el último cierre de oración para que no quede mocho
    pos_corte = max(recorte.rfind("."), recorte.rfind("!"), recorte.rfind("?"))
    if pos_corte != -1 and pos_corte > len(recorte) * 0.4:
        return recorte[: pos_corte + 1].strip()
    return recorte.rstrip(",;:") + "..."


def dividir_mensaje_inteligente(texto: str, limite: int = TELEGRAM_MAX_CHARS) -> list[str]:
    """Divide textos largos en partes <= 4096 caracteres cortando en finales de oración o párrafo."""
    if len(texto) <= limite:
        return [texto]

    partes = []
    restante = texto.strip()

    while restante:
        if len(restante) <= limite:
            partes.append(restante)
            break

        subtexto = restante[:limite]
        pos_corte = -1
        for delimitador in (".\n", "!\n", "?\n", "\n\n", ". ", "! ", "? ", "\n", " "):
            idx = subtexto.rfind(delimitador)
            if idx > pos_corte:
                if delimitador.strip() in (".", "!", "?"):
                    pos_corte = idx + 1
                else:
                    pos_corte = idx

        if pos_corte <= 0:
            pos_corte = limite

        partes.append(restante[:pos_corte].strip())
        restante = restante[pos_corte:].lstrip()

    return [p for p in partes if p]


def tg_request(token: str, method: str, proxies: dict | None, **params) -> dict:
    """Envía una petición HTTP directa a la API de Telegram."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    resp = requests.post(url, json=params, proxies=proxies, timeout=45)
    if not resp.ok:
        print(f"Error de Telegram ({resp.status_code}): {resp.text}")
    resp.raise_for_status()
    return resp.json()


def enviar_texto(token: str, chat_id: int, texto: str, proxies: dict | None) -> None:
    """Envía el mensaje a Telegram asegurando que no supere las 80 palabras."""
    texto_limpio = (texto or "").strip()
    if not texto_limpio:
        print("Aviso: respuesta vacía omitida (no se envía a Telegram).")
        return
    texto_final = recortar_a_palabras(texto_limpio, TARGET_MAX_WORDS)
    for parte in dividir_mensaje_inteligente(texto_final, TELEGRAM_MAX_CHARS):
        tg_request(token, "sendMessage", proxies, chat_id=chat_id, text=parte)


def llamar_gemini(cfg: dict, contents: list, proxies: dict | None) -> str:
    """Llama a un endpoint compatible con Gemini API."""
    base = cfg["host"].rstrip("/")
    if base.endswith("/v1beta"):
        url = f"{base}/models/{cfg['model']}:generateContent"
    else:
        url = f"{base}/v1beta/models/{cfg['model']}:generateContent"

    system_prompt = construir_system_prompt(cfg["role"])
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": cfg["max_tokens"]},
    }
    params = {"key": cfg["api_key"]} if cfg.get("api_key") else {}
    resp = requests.post(url, params=params, json=payload, proxies=proxies, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    parts = data["candidates"][0]["content"]["parts"]
    return "\n".join(p.get("text", "") for p in parts).strip()


def llamar_openai_compatible(cfg: dict, messages: list, proxies: dict | None) -> str:
    """Llama a un endpoint compatible con /v1/chat/completions."""
    base = cfg["host"].rstrip("/")
    if base.endswith("/chat/completions"):
        url = base
    elif base.endswith("/v1"):
        url = f"{base}/chat/completions"
    else:
        url = f"{base}/v1/chat/completions"

    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = f"Bearer {cfg['api_key']}"

    system_prompt = construir_system_prompt(cfg["role"])
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": system_prompt}] + messages,
        "max_tokens": cfg["max_tokens"],
    }

    # Si es OpenRouter, pedir que el razonamiento (thinking) sea breve y silencioso
    if "openrouter.ai" in base.lower():
        payload["reasoning"] = {"enabled": False, "exclude": True}

    resp = requests.post(url, headers=headers, json=payload, proxies=proxies, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    choice = data["choices"][0]
    msg = choice.get("message") or {}

    # Solo tomar el contenido final para que el 'thinking' nunca se envíe al chat
    texto = (msg.get("content") or choice.get("text") or "").strip()
    if not texto:
        print(f"Debug OpenRouter (content vacío; quizá falta max_tokens): {json.dumps(data, ensure_ascii=False)}")
    return texto


def llamar_llm(cfg: dict, history: list, user_text: str, proxies: dict | None) -> str:
    """Enruta el mensaje al formato de API correspondiente y mantiene el historial corto."""
    tipo = resolver_tipo_api(cfg)
    if tipo == "gemini":
        contents = list(history)
        contents.append({"role": "user", "parts": [{"text": user_text}]})
        reply = llamar_gemini(cfg, contents, proxies)
        contents.append({"role": "model", "parts": [{"text": reply}]})
        # Refresca el historial manteniendo solo los últimos MAX_HISTORY_MESSAGES mensajes
        history[:] = contents[-MAX_HISTORY_MESSAGES:]
        return reply

    messages = list(history)
    messages.append({"role": "user", "content": user_text})
    reply = llamar_openai_compatible(cfg, messages, proxies)
    messages.append({"role": "assistant", "content": reply})
    # Refresca el historial manteniendo solo los últimos MAX_HISTORY_MESSAGES mensajes
    history[:] = messages[-MAX_HISTORY_MESSAGES:]
    return reply


def main() -> None:
    """Bucle principal de polling para Pydroid 3."""
    cfg = pedir_datos_en_consola()
    proxies = {"http": cfg["proxy"], "https": cfg["proxy"]} if cfg.get("proxy") else None
    histories: dict[int, list] = {}
    offset = None

    print(f"Bot activo ({resolver_tipo_api(cfg)}). Detén con Stop.")
    while True:
        try:
            params = {"timeout": 25}
            if offset is not None:
                params["offset"] = offset
            data = tg_request(cfg["token"], "getUpdates", proxies, **params)

            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                text = (msg.get("text") or "").strip()
                chat_id = (msg.get("chat") or {}).get("id")
                if not chat_id or not text:
                    continue

                if text.startswith("/start"):
                    histories[chat_id] = []
                    enviar_texto(
                        cfg["token"],
                        chat_id,
                        f"Listo ({resolver_tipo_api(cfg)}). Modelo: {cfg['model']} | max_tokens: {cfg['max_tokens']}",
                        proxies,
                    )
                elif text.startswith("/rol"):
                    nuevo = text[4:].strip()
                    if not nuevo:
                        enviar_texto(cfg["token"], chat_id, f"Rol actual:\n{cfg['role']}", proxies)
                    else:
                        cfg["role"] = nuevo
                        histories[chat_id] = []
                        enviar_texto(cfg["token"], chat_id, "Rol actualizado y memoria limpia.", proxies)
                elif text.startswith("/tokens"):
                    arg = text[7:].strip()
                    if not arg:
                        enviar_texto(cfg["token"], chat_id, f"max_tokens actual: {cfg['max_tokens']}", proxies)
                    else:
                        try:
                            val = int(arg)
                            if val < 1:
                                raise ValueError
                            cfg["max_tokens"] = val
                            enviar_texto(cfg["token"], chat_id, f"max_tokens actualizado a {val}.", proxies)
                        except ValueError:
                            enviar_texto(cfg["token"], chat_id, "Uso: /tokens 1024", proxies)
                elif text.startswith("/tipo"):
                    arg = text[5:].strip().lower()
                    if arg in ("auto", "gemini", "openai"):
                        cfg["api_type"] = arg
                        histories[chat_id] = []
                        enviar_texto(cfg["token"], chat_id, f"Formato cambiado a {arg} y memoria limpia.", proxies)
                    else:
                        enviar_texto(cfg["token"], chat_id, "Uso: /tipo auto|gemini|openai", proxies)
                else:
                    hist = histories.setdefault(chat_id, [])
                    try:
                        reply = llamar_llm(cfg, hist, text, proxies)
                        enviar_texto(cfg["token"], chat_id, reply, proxies)
                    except Exception as e:
                        enviar_texto(cfg["token"], chat_id, f"Error al consultar el host: {e}", proxies)
        except KeyboardInterrupt:
            print("\nDetenido.")
            break
        except Exception as e:
            print(f"Error de red/polling: {e}")
            time.sleep(3)


if __name__ == "__main__":
    main()
actas y respuestas completas."""
    regla_longitud = (
        f"\n\n[INSTRUCCIÓN DE SISTEMA ESTRICTA]: "
        f"Responde de forma clara, directa y completa en un MÁXIMO de {TARGET_MAX_WORDS} palabras exactas. "
        f"No superes bajo ninguna circunstancia las {TARGET_MAX_WORDS} palabras. "
        f"Asegúrate de cerrar siempre tu idea con una oración completa."
    )
    return f"{rol_base.strip()}{regla_longitud}"


def recortar_a_palabras(texto: str, max_palabras: int = TARGET_MAX_WORDS) -> str:
    """Recorta el texto a un máximo de palabras intentando terminar en una oración completa."""
    palabras = texto.split()
    if len(palabras) <= max_palabras:
        return texto

    recorte = " ".join(palabras[:max_palabras])
    # Buscar el último cierre de oración para que no quede mocho
    pos_corte = max(recorte.rfind("."), recorte.rfind("!"), recorte.rfind("?"))
    if pos_corte != -1 and pos_corte > len(recorte) * 0.4:
        return recorte[: pos_corte + 1].strip()
    return recorte.rstrip(",;:") + "..."


def dividir_mensaje_inteligente(texto: str, limite: int = TELEGRAM_MAX_CHARS) -> list[str]:
    """Divide textos largos en partes <= 4096 caracteres cortando en finales de oración o párrafo."""
    if len(texto) <= limite:
        return [texto]

    partes = []
    restante = texto.strip()

    while restante:
        if len(restante) <= limite:
            partes.append(restante)
            break

        subtexto = restante[:limite]
        pos_corte = -1
        for delimitador in (".\n", "!\n", "?\n", "\n\n", ". ", "! ", "? ", "\n", " "):
            idx = subtexto.rfind(delimitador)
            if idx > pos_corte:
                if delimitador.strip() in (".", "!", "?"):
                    pos_corte = idx + 1
                else:
                    pos_corte = idx

        if pos_corte <= 0:
            pos_corte = limite

        partes.append(restante[:pos_corte].strip())
        restante = restante[pos_corte:].lstrip()

    return [p for p in partes if p]


def tg_request(token: str, method: str, proxies: dict | None, **params) -> dict:
    """Envía una petición HTTP directa a la API de Telegram."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    resp = requests.post(url, json=params, proxies=proxies, timeout=45)
    if not resp.ok:
        print(f"Error de Telegram ({resp.status_code}): {resp.text}")
    resp.raise_for_status()
    return resp.json()


def enviar_texto(token: str, chat_id: int, texto: str, proxies: dict | None) -> None:
    """Envía el mensaje a Telegram asegurando que no supere las 80 palabras."""
    texto_limpio = (texto or "").strip()
    if not texto_limpio:
        texto_limpio = "(El modelo devolvió una respuesta vacía)"
    texto_final = recortar_a_palabras(texto_limpio, TARGET_MAX_WORDS)
    for parte in dividir_mensaje_inteligente(texto_final, TELEGRAM_MAX_CHARS):
        tg_request(token, "sendMessage", proxies, chat_id=chat_id, text=parte)


def llamar_gemini(cfg: dict, contents: list, proxies: dict | None) -> str:
    """Llama a un endpoint compatible con Gemini API."""
    base = cfg["host"].rstrip("/")
    if base.endswith("/v1beta"):
        url = f"{base}/models/{cfg['model']}:generateContent"
    else:
        url = f"{base}/v1beta/models/{cfg['model']}:generateContent"

    system_prompt = construir_system_prompt(cfg["role"])
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": cfg["max_tokens"]},
    }
    params = {"key": cfg["api_key"]} if cfg.get("api_key") else {}
    resp = requests.post(url, params=params, json=payload, proxies=proxies, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    parts = data["candidates"][0]["content"]["parts"]
    return "\n".join(p.get("text", "") for p in parts).strip()


def llamar_openai_compatible(cfg: dict, messages: list, proxies: dict | None) -> str:
    """Llama a un endpoint compatible con /v1/chat/completions."""
    base = cfg["host"].rstrip("/")
    if base.endswith("/chat/completions"):
        url = base
    elif base.endswith("/v1"):
        url = f"{base}/chat/completions"
    else:
        url = f"{base}/v1/chat/completions"

    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = f"Bearer {cfg['api_key']}"

    system_prompt = construir_system_prompt(cfg["role"])
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": system_prompt}] + messages,
        "max_tokens": cfg["max_tokens"],
    }
    resp = requests.post(url, headers=headers, json=payload, proxies=proxies, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    choice = data["choices"][0]
    msg = choice.get("message") or {}
    return (msg.get("content") or choice.get("text") or "").strip()


def llamar_llm(cfg: dict, history: list, user_text: str, proxies: dict | None) -> str:
    """Enruta el mensaje al formato de API correspondiente y refresca el historial automáticamente."""
    tipo = resolver_tipo_api(cfg)
    if tipo == "gemini":
        contents = list(history)
        contents.append({"role": "user", "parts": [{"text": user_text}]})
        reply = llamar_gemini(cfg, contents, proxies)
        contents.append({"role": "model", "parts": [{"text": reply}]})
        # Refresca el historial manteniendo solo los últimos MAX_HISTORY_MESSAGES mensajes
        history[:] = contents[-MAX_HISTORY_MESSAGES:]
        return reply

    messages = list(history)
    messages.append({"role": "user", "content": user_text})
    reply = llamar_openai_compatible(cfg, messages, proxies)
    messages.append({"role": "assistant", "content": reply})
    # Refresca el historial manteniendo solo los últimos MAX_HISTORY_MESSAGES mensajes
    history[:] = messages[-MAX_HISTORY_MESSAGES:]
    return reply


def main() -> None:
    """Bucle principal de polling para Pydroid 3."""
    cfg = pedir_datos_en_consola()
    proxies = {"http": cfg["proxy"], "https": cfg["proxy"]} if cfg.get("proxy") else None
    histories: dict[int, list] = {}
    offset = None

    print(f"Bot activo ({resolver_tipo_api(cfg)}). Detén con Stop.")
    while True:
        try:
            params = {"timeout": 25}
            if offset is not None:
                params["offset"] = offset
            data = tg_request(cfg["token"], "getUpdates", proxies, **params)

            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                text = (msg.get("text") or "").strip()
                chat_id = (msg.get("chat") or {}).get("id")
                if not chat_id or not text:
                    continue

                if text.startswith("/start"):
                    histories[chat_id] = []
                    enviar_texto(
                        cfg["token"],
                        chat_id,
                        f"Listo ({resolver_tipo_api(cfg)}). Modelo: {cfg['model']} | max_tokens: {cfg['max_tokens']}",
                        proxies,
                    )
                elif text.startswith("/rol"):
                    nuevo = text[4:].strip()
                    if not nuevo:
                        enviar_texto(cfg["token"], chat_id, f"Rol actual:\n{cfg['role']}", proxies)
                    else:
                        cfg["role"] = nuevo
                        histories[chat_id] = []
                        enviar_texto(cfg["token"], chat_id, "Rol actualizado y memoria limpia.", proxies)
                elif text.startswith("/tokens"):
                    arg = text[7:].strip()
                    if not arg:
                        enviar_texto(cfg["token"], chat_id, f"max_tokens actual: {cfg['max_tokens']}", proxies)
                    else:
                        try:
                            val = int(arg)
                            if val < 1:
                                raise ValueError
                            cfg["max_tokens"] = val
                            enviar_texto(cfg["token"], chat_id, f"max_tokens actualizado a {val}.", proxies)
                        except ValueError:
                            enviar_texto(cfg["token"], chat_id, "Uso: /tokens 1024", proxies)
                elif text.startswith("/tipo"):
                    arg = text[5:].strip().lower()
                    if arg in ("auto", "gemini", "openai"):
                        cfg["api_type"] = arg
                        histories[chat_id] = []
                        enviar_texto(cfg["token"], chat_id, f"Formato cambiado a {arg} y memoria limpia.", proxies)
                    else:
                        enviar_texto(cfg["token"], chat_id, "Uso: /tipo auto|gemini|openai", proxies)
                else:
                    hist = histories.setdefault(chat_id, [])
                    try:
                        reply = llamar_llm(cfg, hist, text, proxies)
                        enviar_texto(cfg["token"], chat_id, reply, proxies)
                    except Exception as e:
                        enviar_texto(cfg["token"], chat_id, f"Error al consultar el host: {e}", proxies)
        except KeyboardInterrupt:
            print("\nDetenido.")
            break
        except Exception as e:
            print(f"Error de red/polling: {e}")
            time.sleep(3)


if __name__ == "__main__":
    main()
