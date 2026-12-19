"""Для разбора DOM достаточно сценария и стилей самого магазина."""

from urllib.parse import urlsplit


def skip_resource(request):
    external = urlsplit(request.url).hostname not in {"www.webscraper.io", "webscraper.io"}
    return external or request.resource_type in {"image", "font", "media"}
