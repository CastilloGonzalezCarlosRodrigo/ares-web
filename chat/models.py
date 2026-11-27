from django.db import models


class MensajeHistorial(models.Model):
    ROL_CHOICES = [
        ("user", "Usuario"),
        ("assistant", "ARES"),
    ]
    rol = models.CharField(max_length=16, choices=ROL_CHOICES)
    contenido = models.TextField()
    es_investigacion = models.BooleanField(default=False)
    visible_en_pantalla = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"[{self.rol}] {self.contenido[:40]}"


class RecordatorioCalendario(models.Model):
    titulo = models.CharField(max_length=200)
    fecha_objetivo = models.DateField()
    hora_objetivo = models.TimeField(null=True, blank=True)
    alerta_mostrada = models.BooleanField(default=False)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha_objetivo", "id"]

    def __str__(self):
        return f"{self.fecha_objetivo} - {self.titulo}"


class NotaConTitulo(models.Model):
    titulo = models.CharField(max_length=150)
    contenido = models.TextField()
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-actualizada_en"]

    def __str__(self):
        return self.titulo