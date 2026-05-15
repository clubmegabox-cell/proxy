"""
Mi Proxy - Reverse proxy para streams de video
Uso: https://miniseries.up.railway.app/proxy?url=https://cdn.example.com/video.m3u8
"""
from flask import Flask, request, Response, abort
import requests
import os
from urllib.parse import unquote, urljoin

app = Flask(__name__)

# ── Configuracion ─────────────────────────────────────────────────────────────
PORT        = int(os.environ.get("PORT", 8080))
HOST        = "0.0.0.0"
MAX_SIZE_MB = 50
TIMEOUT     = 25

# Dominio publico (Railway inyecta RAILWAY_PUBLIC_DOMAIN automaticamente)
PUBLIC_DOMAIN = os.environ.get("RAILWAY_PUBLIC_DOMAIN", f"localhost:{PORT}")
PROXY_BASE    = f"https://{PUBLIC_DOMAIN}/proxy?url="

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

# Dominios CDN permitidos
ALLOWED_DOMAINS = [
    "goodreels.com",
    "farsunpteltd.com", "farsunpteltd.net",
    "flickreels.net", "flickreels.com",
    "crazymaplestudios.com",
    "dramaboxdb.com", "dramabos.asia",
    "netshort.com", "shortmax.com", "starshort.com",
    "dramawave.com", "microdrama.com", "idrama.com",
    "flextv.com", "stardusttv.com", "dramabite.com",
    "shotshort.com", "dramapops.com", "shortwave.com",
    "kalostv.com", "dreameshort.com",
    "akamaized.net", "cloudfront.net", "fastly.net",
]

# Headers que NO se devuelven al cliente
SKIP_RESPONSE_HEADERS = {
    "transfer-encoding", "connection", "keep-alive",
    "content-encoding", "x-cache", "via",
    "x-amz-cf-id", "x-amz-cf-pop", "x-amz-request-id",
}

# Mapa CDN → Referer que acepta ese CDN
REFERER_MAP = {
    "goodreels.com":         "https://goodshort.app/",
    "farsunpteltd.com":      "https://flickreels.net/",
    "farsunpteltd.net":      "https://flickreels.net/",
    "flickreels.net":        "https://flickreels.net/",
    "flickreels.com":        "https://flickreels.net/",
    "crazymaplestudios.com": "https://www.reelshort.com/",
    "dramaboxdb.com":        "https://www.dramabox.com/",
    "dramabos.asia":         "https://www.dramabox.com/",
}


def _is_allowed(url: str) -> bool:
    try:
        from urllib.parse import urlparse
        host = urlparse(url).netloc.lower().lstrip("www.")
        return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)
    except Exception:
        return False


def _get_headers(target_url: str) -> dict:
    """Construye los headers correctos para el CDN destino."""
    from urllib.parse import urlparse
    host = urlparse(target_url).netloc.lower().lstrip("www.")

    referer = "https://goodshort.app/"
    for domain, ref in REFERER_MAP.items():
        if host == domain or host.endswith("." + domain):
            referer = ref
            break

    return {
        "User-Agent":         UA,
        "Accept":             "*/*",
        "Accept-Language":    "es-ES,es;q=0.9,en;q=0.8",
        "Accept-Encoding":    "identity",
        "Referer":            referer,
        "Origin":             referer.rstrip("/"),
        "Sec-Ch-Ua":          '"Chromium";v="124","Google Chrome";v="124"',
        "Sec-Ch-Ua-Mobile":   "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Dest":     "empty",
        "Sec-Fetch-Mode":     "cors",
        "Sec-Fetch-Site":     "cross-site",
        "Cache-Control":      "no-cache",
        "Pragma":             "no-cache",
    }


def _rewrite_m3u8(content: str, base_url: str) -> str:
    """Reescribe URLs del m3u8 para que pasen por este proxy."""
    lines = content.splitlines()
    result = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            seg_url = stripped if stripped.startswith("http") else urljoin(base_url, stripped)
            result.append(f"{PROXY_BASE}{seg_url}")
        else:
            result.append(line)
    return "\n".join(result)


@app.route("/proxy")
@app.route("/proxy/m3u8")
def proxy():
    raw = request.args.get("url", "").strip()
    if not raw:
        abort(400, "Falta el parametro ?url=")

    target_url = unquote(raw)
    if not target_url.startswith("http"):
        abort(400, "URL invalida")

    if not _is_allowed(target_url):
        abort(403, "Dominio no permitido")

    headers = _get_headers(target_url)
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
        abort(504, "Timeout")
    except requests.exceptions.ConnectionError as e:
        abort(502, f"Error de conexion: {e}")
    except Exception as e:
        abort(500, f"Error: {e}")

    resp_headers = {}
    for key, value in resp.headers.items():
        if key.lower() not in SKIP_RESPONSE_HEADERS:
            resp_headers[key] = value

    resp_headers["Access-Control-Allow-Origin"]   = "*"
    resp_headers["Access-Control-Allow-Headers"]  = "Range, Content-Type"
    resp_headers["Access-Control-Expose-Headers"] = "Content-Length, Content-Range"

    content_type = resp.headers.get("Content-Type", "application/octet-stream")
    is_m3u8 = "mpegurl" in content_type.lower() or ".m3u8" in target_url.split("?")[0]

    if is_m3u8:
        content = resp.content.decode("utf-8", errors="replace")
        content = _rewrite_m3u8(content, target_url)
        resp_headers["Content-Type"]   = "application/vnd.apple.mpegurl"
        resp_headers["Content-Length"] = str(len(content.encode("utf-8")))
        return Response(content, status=resp.status_code, headers=resp_headers)

    def generate():
        received  = 0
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


@app.route("/health")
def health():
    return {"status": "ok", "proxy_base": PROXY_BASE}, 200


@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response


if __name__ == "__main__":
    import urllib3
    urllib3.disable_warnings()
    print(f"\n  Proxy corriendo en: {PROXY_BASE}")
    app.run(host=HOST, port=PORT, debug=False, threaded=True, use_reloader=False)
