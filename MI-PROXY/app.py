"""
Mi Proxy - Reverse proxy para streams de video
Uso: http://localhost:8080/proxy?url=https://cdn.example.com/video.m3u8?key=X
"""
from flask import Flask, request, Response, abort
import requests
import re
from urllib.parse import unquote

app = Flask(__name__)

# ── Configuracion ─────────────────────────────────────────────────────────────
PORT        = 8080
HOST        = "0.0.0.0"   # 0.0.0.0 = accesible en red local, 127.0.0.1 = solo local
MAX_SIZE_MB = 50           # tamano maximo de respuesta en MB
TIMEOUT     = 20           # segundos de timeout por peticion

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

# Dominios permitidos (whitelist) - agrega los que necesites
ALLOWED_DOMAINS = [
    "goodreels.com",
    "farsunpteltd.com",
    "farsunpteltd.net",
    "flickreels.net",
    "flickreels.com",
    "crazymaplestudios.com",
    "dramaboxdb.com",
    "dramabos.asia",
    "netshort.com",
    "shortmax.com",
    "starshort.com",
    "dramawave.com",
    "microdrama.com",
    "idrama.com",
    "flextv.com",
    "stardusttv.com",
    "dramabite.com",
    "shotshort.com",
    "dramapops.com",
    "shortwave.com",
    "kalostv.com",
    "dreameshort.com",
    # CDNs genericos
    "akamaized.net",
    "cloudfront.net",
    "fastly.net",
]

# Headers que NO se reenvian al CDN
SKIP_REQUEST_HEADERS = {
    "host", "content-length", "transfer-encoding",
    "connection", "upgrade-insecure-requests",
}

# Headers que NO se devuelven al cliente
SKIP_RESPONSE_HEADERS = {
    "transfer-encoding", "connection", "keep-alive",
    "content-encoding",  # Flask/requests maneja esto
}


def _is_allowed(url: str) -> bool:
    """Verifica que la URL pertenece a un dominio permitido."""
    try:
        from urllib.parse import urlparse
        host = urlparse(url).netloc.lower().lstrip("www.")
        return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)
    except Exception:
        return False


def _get_referer(url: str) -> str:
    """Determina el Referer correcto segun el dominio del CDN."""
    referer_map = {
        "goodreels.com":          "https://goodshort.dramafren.org/",
        "farsunpteltd.com":       "https://flickreels.dramafren.org/",
        "farsunpteltd.net":       "https://flickreels.dramafren.org/",
        "flickreels.net":         "https://flickreels.dramafren.org/",
        "flickreels.com":         "https://flickreels.dramafren.org/",
        "crazymaplestudios.com":  "https://reelshort.dramafren.org/",
        "dramaboxdb.com":         "https://dramabox.dramafren.org/",
        "dramabos.asia":          "https://dramabox.dramafren.org/",
    }
    try:
        from urllib.parse import urlparse
        host = urlparse(url).netloc.lower().lstrip("www.")
        for domain, referer in referer_map.items():
            if host == domain or host.endswith("." + domain):
                return referer
    except Exception:
        pass
    return "https://goodshort.dramafren.org/"


@app.route("/proxy")
def proxy():
    # Obtener y decodificar la URL destino
    raw = request.args.get("url", "").strip()
    if not raw:
        abort(400, "Falta el parametro ?url=")

    target_url = unquote(raw)
    if not target_url.startswith("http"):
        abort(400, "URL invalida")

    # Verificar dominio permitido
    if not _is_allowed(target_url):
        abort(403, "Dominio no permitido")

    # Construir headers para la peticion al CDN
    referer = _get_referer(target_url)
    headers = {
        "User-Agent":      UA,
        "Accept":          "*/*",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "Referer":         referer,
        "Origin":          referer.rstrip("/"),
        "Sec-Fetch-Dest":  "empty",
        "Sec-Fetch-Mode":  "cors",
        "Sec-Fetch-Site":  "cross-site",
    }

    # Reenviar headers del cliente que sean utiles (Range para video seeking)
    for key, value in request.headers:
        if key.lower() in ("range", "if-range"):
            headers[key] = value

    try:
        resp = requests.get(
            target_url,
            headers=headers,
            stream=True,
            timeout=TIMEOUT,
            verify=False,
            allow_redirects=True,
        )
    except requests.exceptions.Timeout:
        abort(504, "Timeout al conectar con el CDN")
    except requests.exceptions.ConnectionError as e:
        abort(502, f"Error de conexion: {e}")
    except Exception as e:
        abort(500, f"Error interno: {e}")

    # Construir headers de respuesta
    resp_headers = {}
    for key, value in resp.headers.items():
        if key.lower() not in SKIP_RESPONSE_HEADERS:
            resp_headers[key] = value

    # CORS - necesario para reproductores web
    resp_headers["Access-Control-Allow-Origin"]  = "*"
    resp_headers["Access-Control-Allow-Headers"] = "Range, Content-Type"
    resp_headers["Access-Control-Expose-Headers"] = "Content-Length, Content-Range"

    content_type = resp.headers.get("Content-Type", "application/octet-stream")

    # Para m3u8: reescribir URLs internas para que tambien pasen por el proxy
    if "mpegurl" in content_type.lower() or target_url.endswith(".m3u8"):
        content = resp.content.decode("utf-8", errors="replace")
        content = _rewrite_m3u8(content, target_url)
        resp_headers["Content-Type"] = "application/vnd.apple.mpegurl"
        resp_headers["Content-Length"] = str(len(content.encode("utf-8")))
        return Response(content, status=resp.status_code, headers=resp_headers)

    # Para otros contenidos (segmentos .ts, mp4): stream directo
    def generate():
        received = 0
        max_bytes = MAX_SIZE_MB * 1024 * 1024
        for chunk in resp.iter_content(chunk_size=65536):
            if chunk:
                received += len(chunk)
                if received > max_bytes:
                    break
                yield chunk

    return Response(
        generate(),
        status=resp.status_code,
        headers=resp_headers,
        content_type=content_type,
    )


@app.route("/proxy/m3u8")
def proxy_m3u8():
    """Alias para compatibilidad con URLs tipo /proxy/m3u8?url=..."""
    return proxy()


def _rewrite_m3u8(content: str, base_url: str) -> str:
    """
    Reescribe las URLs dentro de un archivo m3u8 para que pasen por este proxy.
    Maneja URLs absolutas y relativas.
    """
    from urllib.parse import urljoin
    lines = content.splitlines()
    result = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            # Es una URL de segmento o sub-playlist
            if stripped.startswith("http"):
                seg_url = stripped
            else:
                # URL relativa → convertir a absoluta
                seg_url = urljoin(base_url, stripped)
            # Envolver en este proxy
            result.append(f"http://localhost:{PORT}/proxy?url={seg_url}")
        else:
            result.append(line)
    return "\n".join(result)


@app.route("/health")
def health():
    return {"status": "ok", "port": PORT}, 200


@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response


if __name__ == "__main__":
    import urllib3, os
    urllib3.disable_warnings()
    PORT = int(os.environ.get("PORT", PORT))
    print()
    print("=" * 55)
    print("  MI PROXY - Reverse Proxy para Video Streams")
    print("=" * 55)
    print(f"  URL base: http://localhost:{PORT}/proxy?url=")
    print(f"  Ejemplo:")
    print(f"  http://localhost:{PORT}/proxy?url=https://cdn.example.com/video.m3u8")
    print()
    print(f"  Dominios permitidos: {len(ALLOWED_DOMAINS)}")
    print(f"  Timeout: {TIMEOUT}s  |  Max: {MAX_SIZE_MB}MB")
    print("=" * 55)
    print()
    app.run(host=HOST, port=PORT, debug=False, threaded=True, use_reloader=False)
