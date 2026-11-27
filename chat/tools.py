import calendar
import datetime
import os
import re
import subprocess
import webbrowser
import psutil
from ddgs import DDGS
from .models import NotaConTitulo, RecordatorioCalendario

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTAS_PATH = os.path.join(BASE_DIR, "notas_ares.txt")

MESES_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def _normalizar_texto(texto: str) -> str:
    sin_sufijo = re.sub(r"\(responde breve y directo\)", "", texto, flags=re.IGNORECASE)
    limpio = re.sub(r"[¿?¡!.,;:]", " ", sin_sufijo.lower())
    return re.sub(r"\s+", " ", limpio).strip()


def limpiar_consulta_web(consulta: str) -> str:
    sin_modo = re.sub(r"\(responde breve y directo\)", "", consulta, flags=re.IGNORECASE)
    limpia = re.sub(
        r"\b(en resumen|resumido|por favor|dime|investiga|investigar|busca|buscar)\b",
        "",
        sin_modo,
        flags=re.IGNORECASE,
    )
    limpia = re.sub(r"[¿?¡!]", "", limpia)
    limpia = re.sub(r"\s+", " ", limpia).strip(" .,")
    return limpia if limpia else sin_modo.strip()


def buscar_en_red(consulta: str, max_resultados: int = 3) -> str:
    query_limpia = limpiar_consulta_web(consulta)
    if not query_limpia:
        return ""

    try:
        with DDGS() as ddgs:
            resultados = list(ddgs.text(query_limpia, max_results=max_resultados))
            if not resultados:
                resultados = list(ddgs.text(query_limpia, region="es-es", max_results=max_resultados))

        if not resultados:
            return ""

        bloque = []
        for r in resultados:
            titulo = (r.get("title") or "").strip()
            cuerpo = (r.get("body") or "").strip()
            if titulo or cuerpo:
                bloque.append(f"- {titulo}: {cuerpo}")
        return "\n".join(bloque)
    except Exception as e:
        return f"ERROR_RED: {e}"


def obtener_diagnostico_sistema() -> str:
    cpu = psutil.cpu_percent(interval=0.15)
    ram = psutil.virtual_memory()
    raiz_disco = os.path.abspath(os.sep)
    disco = psutil.disk_usage(raiz_disco)

    try:
        bateria = psutil.sensors_battery()
        estado_bat = (
            f"{bateria.percent}% ({'Conectada' if bateria.power_plugged else 'En batería'})"
            if bateria
            else "N/A"
        )
    except Exception:
        estado_bat = "N/A"

    ram_usada_gb = round(ram.used / (1024**3), 1)
    ram_total_gb = round(ram.total / (1024**3), 1)
    disco_libre_gb = round(disco.free / (1024**3), 1)

    return (
        f"[TELEMETRÍA DEL SISTEMA LOCAL]\n"
        f"• CPU: {cpu}%\n"
        f"• RAM: {ram.percent}% ({ram_usada_gb} GB / {ram_total_gb} GB)\n"
        f"• Disco ({raiz_disco}): {disco.percent}% ocupado ({disco_libre_gb} GB libres)\n"
        f"• Energía: {estado_bat}"
    )


def obtener_noticias_rapidas(tema: str = "tecnología") -> str:
    base = re.sub(r"\(responde breve y directo\)", "", tema or "", flags=re.IGNORECASE).strip()
    if not base:
        base = "tecnología"

    consultas = [f"{base} noticias", f"noticias {base}", f"{base} news"]
    try:
        with DDGS() as ddgs:
            for q in consultas:
                resultados = list(ddgs.text(q, max_results=3))
                if resultados:
                    lineas = [f"[TITULARES // {base.upper()}]"]
                    for r in resultados:
                        titulo = (r.get("title") or "").strip()
                        resumen = (r.get("body") or "").strip()
                        if titulo:
                            lineas.append(f"• {titulo}: {resumen[:140]}")
                    return "\n".join(lineas)
        return f"[NOTICIAS // SIN DATOS]: No encontré titulares recientes sobre '{base}'."
    except Exception as e:
        return f"[ERROR DE NOTICIAS]: {e}"


def _extraer_fecha_de_texto(texto: str) -> tuple[datetime.date | None, str]:
    hoy = datetime.date.today()
    lower = texto.lower()

    if re.search(r"\bhoy\b", lower):
        limpio = re.sub(r"\bhoy\b", "", texto, flags=re.IGNORECASE).strip()
        return hoy, limpio

    if re.search(r"\b(mañana|manana)\b", lower):
        limpio = re.sub(r"\b(mañana|manana)\b", "", texto, flags=re.IGNORECASE).strip()
        return hoy + datetime.timedelta(days=1), limpio

    m_iso = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", texto)
    if m_iso:
        y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return datetime.date(y, m, d), texto.replace(m_iso.group(0), "").strip()
        except ValueError:
            pass

    m_slash = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", texto)
    if m_slash:
        d, m = int(m_slash.group(1)), int(m_slash.group(2))
        y_raw = m_slash.group(3)
        y = int(y_raw) if y_raw and len(y_raw) == 4 else (2000 + int(y_raw) if y_raw else hoy.year)
        if not y_raw and (m, d) < (hoy.month, hoy.day):
            y += 1
        try:
            return datetime.date(y, m, d), texto.replace(m_slash.group(0), "").strip()
        except ValueError:
            pass

    m_mes = re.search(
        r"\b(\d{1,2})\s+(?:de\s+)?(" + "|".join(MESES_ES.keys()) + r")(?:\s+(?:de\s+)?(\d{4}))?\b",
        lower,
    )
    if m_mes:
        d = int(m_mes.group(1))
        m = MESES_ES[m_mes.group(2)]
        y = int(m_mes.group(3)) if m_mes.group(3) else hoy.year
        if not m_mes.group(3) and (m, d) < (hoy.month, hoy.day):
            y += 1
        max_dia = calendar.monthrange(y, m)[1]
        if 1 <= d <= max_dia:
            fecha_obj = datetime.date(y, m, d)
            limpio = re.sub(re.escape(m_mes.group(0)), "", texto, flags=re.IGNORECASE).strip()
            return fecha_obj, limpio

    return None, texto


def procesar_recordatorio_en_mensaje(mensaje: str) -> str | None:
    if len(mensaje.strip()) > 150:
        return None
    lower = _normalizar_texto(mensaje)
    disparadores = ("recuerdame ", "recuérdame ", "recordatorio ", "agendar ", "agenda ")
    for d in disparadores:
        if lower.startswith(d):
            resto = re.sub(r"\(responde breve y directo\)", "", mensaje[len(d):], flags=re.IGNORECASE).strip()
            fecha_obj, sin_fecha = _extraer_fecha_de_texto(resto)
            if not fecha_obj:
                return None
            titulo = re.sub(
                r"\b(el|la|los|las|para|que|de|en|a|dia|día)\b",
                " ",
                sin_fecha,
                flags=re.IGNORECASE,
            )
            titulo = re.sub(r"\s+", " ", titulo).strip(" .,:;¿?¡!")
            if not titulo:
                titulo = resto
            RecordatorioCalendario.objects.create(titulo=titulo, fecha_objetivo=fecha_obj)
            return f"[CALENDARIO // REGISTRADO]: '{titulo}' para el {fecha_obj.strftime('%d/%m/%Y')}."
    return None


def obtener_alertas_calendario_hoy() -> list[dict]:
    hoy = datetime.date.today()
    pendientes = RecordatorioCalendario.objects.filter(fecha_objetivo__lte=hoy, alerta_mostrada=False)
    alertas = []
    for item in pendientes:
        alertas.append({
            "id": item.id,
            "titulo": item.titulo,
            "fecha": item.fecha_objetivo.strftime("%d/%m/%Y"),
            "vencido": item.fecha_objetivo < hoy,
        })
    return alertas


def buscar_nota_referenciada(mensaje: str) -> NotaConTitulo | None:
    m_comillas = re.search(r'(?:nota|apunte)\s+["\']([^"\']+)["\']', mensaje, flags=re.IGNORECASE)
    if m_comillas:
        titulo_buscado = m_comillas.group(1).strip()
        nota = NotaConTitulo.objects.filter(titulo__icontains=titulo_buscado).first()
        if nota:
            return nota

    notas = list(NotaConTitulo.objects.all()[:30])
    lower = mensaje.lower()
    for nota in notas:
        if nota.titulo and nota.titulo.lower() in lower:
            return nota

    if any(
        frase in lower
        for frase in (
            "mis notas",
            "segun mi nota",
            "según mi nota",
            "con mi nota",
            "apoyate en la nota",
            "apóyate en la nota",
        )
    ):
        return notas[0] if notas else None

    return None


def ejecutar_comando_local(mensaje: str) -> str | None:
    texto = mensaje.strip()
    lower = _normalizar_texto(texto)
    if not lower:
        return None

    es_corta = len(texto) <= 120

    # 1. Diagnóstico del sistema
    patrones_sistema = (
        "estado del sistema",
        "estado de sistema",
        "como esta mi sistema",
        "como esta la pc",
        "como anda la pc",
        "diagnostico",
        "telemetria",
        "uso de cpu",
        "uso de ram",
        "revisar sistema",
    )
    if es_corta and (any(p in lower for p in patrones_sistema) or lower in ("sistema", "pc", "recursos", "cpu", "ram")):
        return obtener_diagnostico_sistema()

    # 2. Reloj / fecha
    if es_corta and lower in ("hora", "que hora es", "fecha", "fecha y hora", "que dia es hoy"):
        ahora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        return f"[RELOJ DEL NÚCLEO]: {ahora}"

    # 3. Buscar en YouTube directamente
    m_yt = re.search(
        r"\b(?:busca|buscar)\s+en\s+youtube\s+(?:el\s+canal\s+de\s+|el\s+video\s+de\s+|la\s+cancion\s+de\s+|la\s+canción\s+de\s+)?(.+)",
        lower,
    )
    if es_corta and m_yt:
        termino_yt = m_yt.group(1).strip()
        if termino_yt:
            url_yt = f"https://www.youtube.com/results?search_query={termino_yt.replace(' ', '+')}"
            webbrowser.open(url_yt)
            return f"[YOUTUBE]: Buscando '{termino_yt}' en YouTube."

    # 4. Guardar notas rápidas en bitácora de texto
    if es_corta:
        for prefijo in ("anota ", "anotar ", "nota ", "guardar nota "):
            if lower.startswith(prefijo):
                contenido = re.sub(r"\(responde breve y directo\)", "", texto[len(prefijo):], flags=re.IGNORECASE).strip()
                if not contenido:
                    return "[ARES // ALERTA]: Especifica el texto que deseas guardar."
                marca = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                with open(NOTAS_PATH, "a", encoding="utf-8") as f:
                    f.write(f"[{marca}] {contenido}\n")
                return f'[REGISTRO GUARDADO]: "{contenido}"'

    # 5. Leer notas rápidas
    if es_corta and any(k in lower for k in ("leer notas", "ver notas", "mis notas", "mostrar notas")):
        if not os.path.exists(NOTAS_PATH):
            return "[ARCHIVO VACÍO]: No hay notas guardadas."
        with open(NOTAS_PATH, "r", encoding="utf-8") as f:
            contenido_notas = f.read().strip()
        if not contenido_notas:
            return "[ARCHIVO VACÍO]: No hay notas guardadas."
        return f"[BITÁCORA LOCAL]:\n{contenido_notas}"

    # 6. Abrir aplicaciones o sitios web
    if es_corta:
        for prefijo in ("abre ", "abrir "):
            if lower.startswith(prefijo):
                objetivo = lower[len(prefijo):].strip()
                sitios = {
                    "youtube": "https://www.youtube.com",
                    "github": "https://github.com",
                    "google": "https://www.google.com",
                    "gmail": "https://mail.google.com",
                }
                if objetivo in sitios:
                    webbrowser.open(sitios[objetivo])
                    return f"[ENLACE EXTERNO]: Abriendo {objetivo.upper()}."

                apps = {
                    "calculadora": "calc.exe",
                    "bloc de notas": "notepad.exe",
                    "notepad": "notepad.exe",
                    "explorador": "explorer.exe",
                    "cmd": "cmd.exe",
                    "vs code": "code",
                    "vscode": "code",
                }
                if objetivo in apps:
                    subprocess.Popen(apps[objetivo], shell=True)
                    return f"[EJECUCIÓN LOCAL]: Iniciando {objetivo.upper()}."

    # 7. Consultar eventos guardados en el calendario
    patrones_calendario = (
        "que tengo en mi calendario",
        "tengo en mi calendario",
        "ver calendario",
        "mis eventos",
        "eventos tengo",
        "que eventos",
        "recordatorios",
    )
    if es_corta and any(p in lower for p in patrones_calendario):
        eventos = list(RecordatorioCalendario.objects.all())
        if not eventos:
            return "[CALENDARIO]: No tienes eventos ni recordatorios registrados."
        lineas = ["[EVENTOS EN CALENDARIO]"]
        for ev in eventos:
            lineas.append(f"• {ev.fecha_objetivo.strftime('%d/%m/%Y')}: {ev.titulo}")
        return "\n".join(lineas)

    # 8. Noticias / titulares rápidos
    if es_corta:
        for prefijo in ("noticias de ", "noticias sobre ", "titulares de ", "titulares sobre "):
            if lower.startswith(prefijo):
                tema_not = texto[len(prefijo):].strip()
                return obtener_noticias_rapidas(tema_not)
        if lower in ("noticias", "titulares", "ultimas noticias"):
            return obtener_noticias_rapidas("tecnología")

    # 9. Música / servicios rápidos
    if es_corta:
        for prefijo in ("pon musica de ", "pon música de ", "reproduce ", "escuchar "):
            if lower.startswith(prefijo):
                busqueda_mus = re.sub(r"\(responde breve y directo\)", "", texto[len(prefijo):], flags=re.IGNORECASE).strip()
                if not busqueda_mus:
                    webbrowser.open("https://music.youtube.com")
                    return "[SERVICIO DE MÚSICA]: Abriendo YouTube Music."
                url_yt = f"https://www.youtube.com/results?search_query={busqueda_mus.replace(' ', '+')}"
                webbrowser.open(url_yt)
                return f"[SERVICIO DE MÚSICA]: Buscando '{busqueda_mus}' en YouTube."

    return None