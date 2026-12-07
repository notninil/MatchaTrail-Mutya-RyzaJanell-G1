"""Contain application traffic before sessions or views can run."""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse


def maintenance_enabled(value):
    if value not in ("0", "1"):
        raise ImproperlyConfigured("DJANGO_MAINTENANCE_MODE must be 0 or 1.")
    return value == "1"


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info == "/healthz/" and request.method in ("GET", "HEAD"):
            response = HttpResponse(
                "OK\n" if request.method == "GET" else "",
                content_type="text/plain; charset=utf-8",
            )
        elif settings.MAINTENANCE_MODE:
            response = HttpResponse(
                """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MatchaTrail maintenance</title>
<style>body{margin:0;background:#f6eedb;color:#25382b;font:1rem Georgia,serif}
main{max-width:28rem;margin:15vh auto;padding:1.75rem}
h1{font-size:clamp(2rem,8vw,3rem);margin:.25em 0}
p{line-height:1.55}</style>
<main><p>MatchaTrail</p><h1>Temporarily closed</h1>
<p>The passport is undergoing scheduled maintenance. Please try again shortly.</p>
</main></html>""",
                status=503,
            )
            response["Retry-After"] = "300"
        else:
            return self.get_response(request)
        response["Cache-Control"] = "no-store"
        response["X-Frame-Options"] = "DENY"
        return response
