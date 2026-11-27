import datetime
import json
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST, require_http_methods
from .models import MensajeHistorial, NotaConTitulo, RecordatorioCalendario
from .services import detectar_investigacion, stream_respuesta_ares
from .tools import obtener_alertas_calendario_hoy


def index(request):
    mensajes_visibles = MensajeHistorial.objects.filter(visible_en_pantalla=True)
    historial = [{"role": m.rol, "content": m.contenido} for m in mensajes_visibles]
    return render(request, "chat/index.html", {"historial": historial})


@require_POST
def preguntar_ia(request):
    try:
        body = json.loads(request.body)
        mensaje = body.get("mensaje", "").strip()
        if not mensaje:
            return JsonResponse({"error": "Directiva vacía."}, status=400)

        es_inv, _ = detectar_investigacion(mensaje)

        todos_los_mensajes = list(MensajeHistorial.objects.values("rol", "contenido").order_by("-id")[:12])
        todos_los_mensajes.reverse()
        historial = [{"role": m["rol"], "content": m["contenido"]} for m in todos_los_mensajes]

        MensajeHistorial.objects.create(
            rol="user",
            contenido=mensaje,
            es_investigacion=es_inv,
            visible_en_pantalla=True,
        )

        def generador_stream():
            fragmentos = []
            for fragmento in stream_respuesta_ares(mensaje, historial):
                fragmentos.append(fragmento)
                yield fragmento

            respuesta_completa = "".join(fragmentos).strip()
            if respuesta_completa:
                MensajeHistorial.objects.create(
                    rol="assistant",
                    contenido=respuesta_completa,
                    es_investigacion=es_inv,
                    visible_en_pantalla=True,
                )

        return StreamingHttpResponse(generador_stream(), content_type="text/plain; charset=utf-8")

    except json.JSONDecodeError:
        return JsonResponse({"error": "Formato JSON inválido."}, status=400)


@require_POST
def limpiar_memoria(request):
    MensajeHistorial.objects.filter(visible_en_pantalla=True).update(visible_en_pantalla=False)
    return JsonResponse({"status": "ok", "persistente": True})


@require_http_methods(["GET", "POST", "DELETE"])
def api_calendario(request):
    if request.method == "GET":
        eventos = [
            {
                "id": e.id,
                "titulo": e.titulo,
                "fecha": e.fecha_objetivo.strftime("%Y-%m-%d"),
                "fecha_fmt": e.fecha_objetivo.strftime("%d/%m/%Y"),
                "alerta_mostrada": e.alerta_mostrada,
            }
            for e in RecordatorioCalendario.objects.all()
        ]
        alertas = obtener_alertas_calendario_hoy()
        return JsonResponse({"eventos": eventos, "alertas": alertas})

    if request.method == "POST":
        data = json.loads(request.body)
        titulo = (data.get("titulo") or "").strip()
        fecha_str = (data.get("fecha") or "").strip()
        if not titulo or not fecha_str:
            return JsonResponse({"error": "Falta título o fecha."}, status=400)
        fecha_obj = datetime.date.fromisoformat(fecha_str)
        evento = RecordatorioCalendario.objects.create(titulo=titulo, fecha_objetivo=fecha_obj)
        return JsonResponse({
            "id": evento.id,
            "titulo": evento.titulo,
            "fecha": evento.fecha_objetivo.strftime("%Y-%m-%d"),
            "fecha_fmt": evento.fecha_objetivo.strftime("%d/%m/%Y"),
        }, status=201)

    evento_id = request.GET.get("id")
    marcar_alerta = request.GET.get("marcar_alerta") == "1"
    if not evento_id:
        return JsonResponse({"error": "Falta id."}, status=400)
    evento = RecordatorioCalendario.objects.filter(id=evento_id).first()
    if not evento:
        return JsonResponse({"error": "No encontrado."}, status=404)
    if marcar_alerta:
        evento.alerta_mostrada = True
        evento.save(update_fields=["alerta_mostrada"])
    else:
        evento.delete()
    return JsonResponse({"status": "ok"})


@require_http_methods(["GET", "POST", "DELETE"])
def api_notas(request):
    if request.method == "GET":
        notas = [
            {
                "id": n.id,
                "titulo": n.titulo,
                "contenido": n.contenido,
                "actualizada_en": n.actualizada_en.strftime("%d/%m/%Y %H:%M"),
            }
            for n in NotaConTitulo.objects.all()
        ]
        return JsonResponse({"notas": notas})

    if request.method == "POST":
        data = json.loads(request.body)
        nota_id = data.get("id")
        titulo = (data.get("titulo") or "").strip()
        contenido = (data.get("contenido") or "").strip()
        if not titulo or not contenido:
            return JsonResponse({"error": "La nota requiere título y contenido."}, status=400)

        if nota_id:
            nota = NotaConTitulo.objects.filter(id=nota_id).first()
            if nota:
                nota.titulo = titulo
                nota.contenido = contenido
                nota.save()
                return JsonResponse({"id": nota.id, "titulo": nota.titulo, "contenido": nota.contenido})

        nota = NotaConTitulo.objects.create(titulo=titulo, contenido=contenido)
        return JsonResponse({"id": nota.id, "titulo": nota.titulo, "contenido": nota.contenido}, status=201)

    nota_id = request.GET.get("id")
    if not nota_id:
        return JsonResponse({"error": "Falta id."}, status=400)
    NotaConTitulo.objects.filter(id=nota_id).delete()
    return JsonResponse({"status": "ok"})