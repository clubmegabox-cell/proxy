MI PROXY - Reverse Proxy para Video Streams
============================================

COMO USAR:
----------
1. Ejecuta "INSTALAR DEPENDENCIAS.bat" (solo la primera vez)
2. Ejecuta "INICIAR PROXY.bat"
3. El proxy queda corriendo en: http://localhost:8080

FORMATO DE URL:
---------------
http://localhost:8080/proxy?url=https://cdn.example.com/video.m3u8?key=ABC&ts=123

EJEMPLO REAL:
-------------
http://localhost:8080/proxy?url=https://acfs1.goodreels.com/ets/books/538/31001211538/607635/svjsbvhd9z/720p/xya33jmou7_720p.m3u8?gs_k=UgNaXwtQ...&gs_s=babf9e1f

COMO FUNCIONA:
--------------
- Recibe la URL del CDN en el parametro ?url=
- Hace la peticion al CDN con los headers correctos (Referer, Origin, User-Agent)
- Devuelve el contenido al cliente (stream directo para .ts y .mp4)
- Para archivos .m3u8: reescribe las URLs internas para que tambien pasen por el proxy

CONFIGURACION (en app.py):
--------------------------
PORT        = 8080     -> Puerto donde corre el proxy
HOST        = 0.0.0.0  -> 0.0.0.0 = red local, 127.0.0.1 = solo este PC
MAX_SIZE_MB = 50       -> Tamano maximo de respuesta
TIMEOUT     = 20       -> Segundos de espera por peticion

AGREGAR DOMINIOS PERMITIDOS:
-----------------------------
Edita la lista ALLOWED_DOMAINS en app.py y agrega el dominio del CDN.

USAR EN TUS SCRAPERS:
---------------------
En lugar de:
  https://goodshort.dramafren.org/proxy?url=https://acfs1.goodreels.com/...

Usa:
  http://localhost:8080/proxy?url=https://acfs1.goodreels.com/...

O si tienes el proxy en un servidor:
  http://TU-IP:8080/proxy?url=https://acfs1.goodreels.com/...
