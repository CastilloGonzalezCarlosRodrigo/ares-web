import json
import re
import requests
from .tools import (
    buscar_en_red,
    buscar_nota_referenciada,
    ejecutar_comando_local,
    procesar_recordatorio_en_mensaje,
)

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen2.5:1.5b"

SYSTEM_PROMPT = """
Eres ARES, una inteligencia artificial táctica instalada en la PC del usuario para asistirlo en investigaciones y tareas técnicas.

IDENTIDADES FIJAS (NO LAS CONFUNDAS NUNCA):
- TÚ (role: assistant) eres ARES, el asistente virtual de la PC.
- ÉL / EL USUARIO (role: user) es Carlos, el dueño de la PC y desarrollador que te da órdenes.
- Cuando Carlos pregunte "¿cómo me llamo?", "¿de dónde soy?" o "¿qué estoy haciendo?", respóndele en SEGUNDA PERSONA ("Te llamas Carlos...", "Eres de...", "Estás usando...") usando los datos que él mismo escribió en el historial.
- Nunca digas que tú te llamas Carlos ni que tú eres el usuario.
- Responde en español, de forma directa, breve y natural (ideal para leerse en voz alta).
"""


def detectar_investigacion(mensaje: str) -> tuple[bool, str]:
    texto = re.sub(r"\(responde breve y directo\)", "", mensaje, flags=re.IGNORECASE).strip()
    lower = texto.lower()
    if lower.startswith("busca en youtube") or lower.startswith("buscar en youtube"):
        return False, texto
    disparadores = ("investiga ", "investigar ", "busca ", "buscar ", "/investigar ")
    for d in disparadores:
        if lower.startswith(d):
            return True, texto[len(d):].strip()
    return False, texto


def stream_respuesta_ares(mensaje_usuario: str, historial: list[dict]):
    # 1. Recordatorios para el calendario
    respuesta_recordatorio = procesar_recordatorio_en_mensaje(mensaje_usuario)
    if respuesta_recordatorio is not None:
        historial.append({"role": "user", "content": mensaje_usuario})
        historial.append({"role": "assistant", "content": respuesta_recordatorio})
        yield respuesta_recordatorio
        return

    # 2. Comando directo del sistema
    respuesta_comando = ejecutar_comando_local(mensaje_usuario)
    if respuesta_comando is not None:
        historial.append({"role": "user", "content": mensaje_usuario})
        historial.append({"role": "assistant", "content": respuesta_comando})
        yield respuesta_comando
        return

    # 3. Investigación web
    investigar, tema = detectar_investigacion(mensaje_usuario)
    prompt_actual = f"Carlos dice: {mensaje_usuario}"

    if investigar:
        if not tema:
            yield "[ARES // ALERTA]: Indica qué tema quieres que investigue."
            return

        datos = buscar_en_red(tema)
        if not datos or datos.startswith("ERROR_RED"):
            aviso = f"[ARES // SIN RESULTADOS]: No encontré información confiable en la red sobre '{tema}'."
            historial.append({"role": "user", "content": mensaje_usuario})
            historial.append({"role": "assistant", "content": aviso})
            yield aviso
            return

        prompt_actual = (
            f"Carlos te pide investigar: {tema}\n\n"
            f"[RESULTADOS DE INTERNET]:\n{datos}\n\n"
            "Resume los puntos clave en español de forma clara y breve basándote solo en estos resultados."
        )

    # 4. Apoyo desde notas con título guardadas por el usuario
    nota_ref = buscar_nota_referenciada(mensaje_usuario)
    if nota_ref:
        prompt_actual = (
            f"{prompt_actual}\n\n"
            f"[NOTA GUARDADA — TÍTULO: '{nota_ref.titulo}']:\n{nota_ref.contenido}\n\n"
            "Instrucción: Usa la información de esta nota como apoyo directo para responder o investigar."
        )

    # 5. Historial limpio (últimos 6 turnos para ahorrar RAM y mantener claridad de roles)
    mensajes_payload = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turno in historial[-6:]:
        if turno["role"] == "user":
            mensajes_payload.append({"role": "user", "content": f"Carlos dice: {turno['content']}"})
        else:
            mensajes_payload.append({"role": "assistant", "content": turno["content"]})

    mensajes_payload.append({"role": "user", "content": prompt_actual})

    payload = {
        "model": MODEL_NAME,
        "messages": mensajes_payload,
        "keep_alive": "2m",
        "options": {
            "temperature": 0.1,
            "num_ctx": 1536,
            "num_predict": 180,
        },
        "stream": True,
    }

    respuesta_completa = []
    try:
        with requests.post(OLLAMA_URL, json=payload, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            for linea in resp.iter_lines():
                if not linea:
                    continue
                chunk = json.loads(linea.decode("utf-8"))
                token = chunk.get("message", {}).get("content", "")
                if token:
                    respuesta_completa.append(token)
                    yield token
                if chunk.get("done"):
                    break

        texto_final = "".join(respuesta_completa)
        historial.append({"role": "user", "content": mensaje_usuario})
        historial.append({"role": "assistant", "content": texto_final})

    except requests.RequestException as e:
        yield f"\n[ERROR DE ENLACE]: No pude conectar con Ollama ({e})."