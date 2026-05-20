from django.http import JsonResponse
from django.urls import path


def health(_request):
    return JsonResponse({"ok": True, "service": "ws_gateway"})


urlpatterns = [
    path("healthz", health),
]
