"""Raíces: quita el fondo de las fotos de las piezas y pone un fondo de estudio.

Lo ejecuta GitHub Actions (.github/workflows/raices-fondos.yml) cuando el CRM lo pide.
Lee las fotos de la rama de datos, las procesa y guarda las nuevas en la misma rama,
con un archivo que dice qué foto nueva reemplaza a cuál. El CRM lo lee y cambia las fotos.
También guarda la máscara del recorte (PNG en gris) para que el CRM la pueda corregir a mano.
Si el pedido trae correcciones (editor «Ajustar recorte» del CRM), se parte de la máscara guardada,
se ajusta el borde y se aplican las pinceladas (recuperar / borrar) a resolución completa.

Modelo: BiRefNet_lite (licencia MIT), https://huggingface.co/onnx-community/BiRefNet_lite-ONNX
"""
import base64
import hashlib
import io
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request

import cv2
import numpy as np
from PIL import Image, ImageOps

MODELO_URL = "https://huggingface.co/onnx-community/BiRefNet_lite-ONNX/resolve/de15b22ba131738a16dff04aab8bdf8dc32e3ac1/onnx/model.onnx"
MODELO_SHA256 = "5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333"
N = 1024
MAX_LADO = 3840
MAX_T = 1600

# fondo: (color del centro, color de las orillas, fuerza de la sombra)
ESTILOS = {
    "crema": ((250, 246, 239), (228, 216, 198), 0.42),
    "blanco": ((255, 255, 255), (234, 234, 231), 0.34),
    "salvia": ((208, 216, 198), (150, 163, 137), 0.48),
    "bosque": ((66, 86, 71), (25, 35, 29), 0.62),
}


# ---------- modelo ----------
def ruta_modelo():
    d = os.environ.get("RAICES_MODELO_DIR") or os.path.expanduser("~/.cache/raices-modelo")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "birefnet_lite.onnx")
    if not os.path.exists(p) or sha256(p) != MODELO_SHA256:
        print("Descargando el modelo…", flush=True)
        urllib.request.urlretrieve(MODELO_URL, p + ".tmp")
        if sha256(p + ".tmp") != MODELO_SHA256:
            raise SystemExit("El modelo descargado no coincide con el esperado.")
        os.replace(p + ".tmp", p)
    return p


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


_sesion = None


def sesion():
    global _sesion
    if _sesion is None:
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.enable_mem_pattern = False
        _sesion = ort.InferenceSession(ruta_modelo(), so, providers=["CPUExecutionProvider"])
    return _sesion


def mascara(rgb):
    """rgb: uint8 HxWx3 -> alfa float32 HxW en 0..1 (salida del modelo, sin refinar)."""
    h, w = rgb.shape[:2]
    x = cv2.resize(rgb, (N, N), interpolation=cv2.INTER_AREA if max(h, w) > N else cv2.INTER_LINEAR).astype(np.float32) / 255
    x = (x - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    s = sesion()
    m = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    m = 1 / (1 + np.exp(-m))
    return cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)


# ---------- refinar el recorte ----------
def filtro_guiado(guia, p, r, eps):
    """Filtro guiado rápido (He et al.): ajusta los bordes de la máscara a los de la foto."""
    s = 4
    h, w = guia.shape
    gs = cv2.resize(guia, (w // s, h // s), interpolation=cv2.INTER_AREA)
    ps = cv2.resize(p, (w // s, h // s), interpolation=cv2.INTER_AREA)
    rs = max(1, r // s)
    caja = lambda a: cv2.boxFilter(a, -1, (2 * rs + 1, 2 * rs + 1))
    mi, mp = caja(gs), caja(ps)
    cov = caja(gs * ps) - mi * mp
    var = caja(gs * gs) - mi * mi
    a = cov / (var + eps)
    b = mp - a * mi
    a = cv2.resize(caja(a), (w, h), interpolation=cv2.INTER_LINEAR)
    b = cv2.resize(caja(b), (w, h), interpolation=cv2.INTER_LINEAR)
    return a * guia + b


def refinar(rgb, m):
    h, w = m.shape
    lado = max(h, w)
    gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    a = filtro_guiado(gris, m, max(4, lado // 400), 1e-4).clip(0, 1)
    # solo se afinan los bordes: lejos del borde manda la máscara del modelo
    borde = cv2.dilate(((m > 0.03) & (m < 0.97)).astype(np.uint8), np.ones((5, 5), np.uint8), iterations=max(1, lado // 600)).astype(bool)
    a = np.where(borde, a, m)
    a = cv2.erode(a, np.ones((3, 3), np.uint8), iterations=max(1, lado // 2500))  # sin halo del fondo viejo
    a = np.clip((a - 0.06) / 0.88, 0, 1)
    a = a * a * (3 - 2 * a)
    # quitar manchas sueltas del fondo (se conservan las partes grandes, aunque estén separadas)
    n, et, st, _ = cv2.connectedComponentsWithStats((a > 0.5).astype(np.uint8), 8)
    if n > 2:
        areas = st[1:, cv2.CC_STAT_AREA]
        grande = areas.max()
        quitar = np.zeros(n, bool)
        quitar[1:] = areas < grande * 0.015
        fuera = quitar[et]
        zona = cv2.dilate(fuera.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=3).astype(bool)
        a = np.where(fuera | (zona & (et == 0)), 0, a)
    return a.astype(np.float32)


def color_frente(rgb, a):
    """Quita el halo del fondo viejo en los bordes: en los pixeles semitransparentes usa el color del objeto cercano."""
    f = rgb.astype(np.float32)
    nucleo = (a > 0.92).astype(np.float32)
    lado = max(a.shape)
    k = max(3, lado // 300) | 1
    num = cv2.GaussianBlur(f * nucleo[..., None], (0, 0), k)
    den = cv2.GaussianBlur(nucleo, (0, 0), k)[..., None]
    est = np.where(den > 1e-3, num / np.maximum(den, 1e-3), f)
    t = np.clip((a - 0.55) / 0.4, 0, 1)[..., None]
    return f * t + est * (1 - t)


# ---------- componer ----------
def fondo(w, h, estilo, cx, cy):
    c0, c1, _ = ESTILOS[estilo]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - cx) / w) ** 2 + ((yy - cy) / h * (h / w) ** 0.5) ** 2) / 0.78
    d = np.clip(d, 0, 1)
    d = d * d * (3 - 2 * d)
    c0, c1 = np.array(c0, np.float32), np.array(c1, np.float32)
    bg = c0 + (c1 - c0) * d[..., None]
    rng = np.random.default_rng(7)
    bg += rng.normal(0, 0.9, (h, w, 1)).astype(np.float32)  # grano fino: evita las bandas del degradado
    return bg


def componer(rgb, a, estilo):
    h, w = a.shape
    f = color_frente(rgb, a)
    ys, xs = np.where(a > 0.3)
    if len(ys) < 50:
        raise ValueError("No se encontró la pieza en la foto")
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    bw, bh = x1 - x0, y1 - y0
    # encuadre: la pieza centrada y con aire alrededor, en el mismo tamaño de la foto.
    # Si la pieza toca el borde de la foto (quedó cortada), se deja donde está para no mostrar el corte.
    m = 3
    if x0 <= m or y0 <= m or x1 >= w - m or y1 >= h - m:
        s, ox, oy = 1.0, 0.0, 0.0
    else:
        s = min(0.80 * w / bw, 0.82 * h / bh, 1.35)
        ox = w / 2 - (x0 + bw / 2) * s
        oy = (h - bh * s) / 2 + 0.025 * h - y0 * s
    M = np.float32([[s, 0, ox], [0, s, oy]])
    f = cv2.warpAffine(f, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    a = cv2.warpAffine(a, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0).clip(0, 1)
    pie = y1 * s + oy  # la base de la pieza
    alto = bh * s
    bg = fondo(w, h, estilo, w / 2, h * 0.45)
    fuerza = ESTILOS[estilo][2]
    # sombras: una de contacto bajo la base y una suave alrededor
    yy = np.arange(h, dtype=np.float32)[:, None]
    banda = a * ((yy > pie - alto * 0.07) & (yy <= pie + 2))
    plana = cv2.warpAffine(banda, np.float32([[1, 0, 0], [0, 0.22, pie * 0.78]]), (w, h), flags=cv2.INTER_LINEAR)
    s1 = cv2.GaussianBlur(plana, (0, 0), w * 0.022) * 2.2
    contacto = cv2.warpAffine(a * ((yy > pie - alto * 0.02) & (yy <= pie + 2)), np.float32([[1, 0, 0], [0, 0.3, pie * 0.7 + h * 0.002]]), (w, h))
    s2 = cv2.GaussianBlur(contacto, (0, 0), w * 0.005) * 1.6
    s3 = cv2.GaussianBlur(cv2.warpAffine(a, np.float32([[1, 0, 0], [0, 1, h * 0.012]]), (w, h)), (0, 0), w * 0.035) * 0.35
    sombra = 1 - (1 - np.clip(s1, 0, 1) * 0.55) * (1 - np.clip(s2, 0, 1) * 0.6) * (1 - np.clip(s3, 0, 1) * 0.5)
    sombra = (sombra * fuerza)[..., None]
    bg = bg * (1 - sombra) + bg * 0.32 * sombra
    a3 = a[..., None]
    out = f * a3 + bg * (1 - a3)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def leer_png(png, w, h, color=False):
    m = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED if color else cv2.IMREAD_GRAYSCALE)
    if m is None:
        raise ValueError("Una imagen del recorte no se pudo leer")
    m = m.astype(np.float32) / (65535 if m.dtype == np.uint16 else 255)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR) if m.shape[:2] != (h, w) else m


def ajustar_borde(a, d):
    """Agranda (d > 0) o achica (d < 0) el recorte d pixeles, con borde suave. Igual que la vista previa del CRM."""
    if not d:
        return a
    s = abs(d) * 0.7 + 1
    b = cv2.GaussianBlur(a, (0, 0), s)
    th = 0.5 * math.erfc(d / s / math.sqrt(2))
    x = np.clip((b - (th - 0.08)) / 0.16, 0, 1)
    return x * x * (3 - 2 * x)


def corregir(a, fix, png_ed):
    """fix: {"d": borde en fracción del ancho}; png_ed: pinceladas en RGBA (rojo = 255 recuperar / 0 borrar, alfa = cuánto)."""
    h, w = a.shape
    a = ajustar_borde(a, float(fix.get("d") or 0) * w)
    if png_ed:
        ed = cv2.imdecode(np.frombuffer(png_ed, np.uint8), cv2.IMREAD_UNCHANGED)
        if ed is None or ed.ndim != 3 or ed.shape[2] != 4:
            raise ValueError("Las correcciones del recorte no se pudieron leer")
        ed = ed.astype(np.float32) / 255
        e, v = ed[..., 3], ed[..., 2] * ed[..., 3]  # se escala premultiplicado para no oscurecer las orillas
        e = cv2.resize(e, (w, h), interpolation=cv2.INTER_LINEAR)
        v = cv2.resize(v, (w, h), interpolation=cv2.INTER_LINEAR)
        a = a * (1 - e) + v
    return a.clip(0, 1).astype(np.float32)


def png_mascara(a):
    ok, b = cv2.imencode(".png", np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    return b.tobytes()


def procesar(datos, estilo, masc=None, fix=None, png_ed=None):
    """datos: bytes de la foto; masc: PNG de la máscara guardada (opcional); fix/png_ed: correcciones del editor.
    Devuelve (jpg 4K, jpg 1600, proporción, png de la máscara final)."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert("RGB")
    if max(im.size) > MAX_LADO:
        k = MAX_LADO / max(im.size)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    rgb = np.asarray(im)
    a = leer_png(masc, im.width, im.height) if masc else refinar(rgb, mascara(rgb))
    if fix is not None:
        a = corregir(a, fix, png_ed)
    out = Image.fromarray(componer(rgb, a, estilo))
    bw = io.BytesIO()
    out.save(bw, "JPEG", quality=92, subsampling=0, optimize=True, progressive=True)
    k = min(1, MAX_T / max(out.size))
    bt = io.BytesIO()
    out.resize((round(out.width * k), round(out.height * k)), Image.LANCZOS).save(bt, "JPEG", quality=86, optimize=True, progressive=True)
    return bw.getvalue(), bt.getvalue(), round(out.width / out.height, 3), png_mascara(a)


# ---------- GitHub ----------
API = "https://api.github.com/repos/" + os.environ.get("GITHUB_REPOSITORY", "")


def gh(method, path, body=None, raw=False):
    for intento in range(6):
        req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
        req.add_header("Accept", "application/vnd.github.raw" if raw else "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = r.read()
                return d if raw else (json.loads(d) if d else None)
        except urllib.error.HTTPError as e:
            if e.code in (409, 422) and path.startswith("/git/refs/"):
                raise
            if (e.code >= 500 or e.code in (403, 429)) and intento < 5:
                time.sleep(3 * (intento + 1))
                continue
            raise
        except urllib.error.URLError:
            time.sleep(3 * (intento + 1))
    raise RuntimeError("GitHub no respondió")


def guardar(rama, entradas, mensaje):
    for intento in range(8):
        head = gh("GET", "/git/ref/heads/" + rama)["object"]["sha"]
        base = gh("GET", "/git/commits/" + head)["tree"]["sha"]
        t = gh("POST", "/git/trees", {"base_tree": base, "tree": entradas})
        c = gh("POST", "/git/commits", {"message": mensaje, "tree": t["sha"], "parents": [head]})
        try:
            gh("PATCH", "/git/refs/heads/" + rama, {"sha": c["sha"], "force": False})
            return
        except urllib.error.HTTPError as e:
            if e.code in (409, 422):
                time.sleep(1 + intento)
                continue
            raise
    raise RuntimeError("No se pudo guardar en GitHub")


def blob(datos):
    return gh("POST", "/git/blobs", {"content": base64.b64encode(datos).decode(), "encoding": "base64"})["sha"]


def main():
    p = json.loads(os.environ["PEDIDO"])
    rama, pedido, estilo, fotos = p.get("rama", "raices-datos"), str(p.get("pedido", "")), p.get("estilo"), p.get("fotos") or []
    if not re.fullmatch(r"raices-[a-z0-9-]{1,40}", rama) or not re.fullmatch(r"[a-z0-9]{6,40}", pedido) or estilo not in ESTILOS:
        raise SystemExit("Pedido inválido")
    fotos = [f for f in fotos if isinstance(f, str) and re.fullmatch(r"[a-f0-9]{16,64}", f)][:400]
    hexa = lambda x: isinstance(x, str) and re.fullmatch(r"[a-f0-9]{16,64}", x)
    # correcciones del editor: {foto original: {"m": máscara guardada, "e": pinceladas (png) o null, "d": borde}}
    mascaras = {}
    for k, v in (p.get("mascaras") or {}).items():
        if hexa(k) and isinstance(v, dict) and hexa(v.get("m")) and (v.get("e") is None or hexa(v.get("e"))) and isinstance(v.get("d", 0), (int, float)) and abs(v.get("d", 0)) <= 0.05:
            mascaras[k] = v
    parte, partes = int(os.environ.get("PARTE", "0")), int(os.environ.get("PARTES", "1"))
    mias = fotos[parte::partes]
    dir_fotos, dir_ped = "raices/fotos/", "raices/crm/fondos/" + pedido + "/"
    print(f"Pedido {pedido}: {len(mias)} de {len(fotos)} fotos, fondo {estilo}", flush=True)
    sesion()
    lote, entradas, mapa, errores, n = 0, [], {}, {}, 0

    def subir_lote():
        nonlocal lote, entradas, mapa, errores
        if not mapa and not errores:
            return
        man = json.dumps({"estilo": estilo, "mapa": mapa, "errores": errores})
        entradas.append({"path": f"{dir_ped}{parte}-{lote}.json", "mode": "100644", "type": "blob", "content": man})
        guardar(rama, entradas, f"Raíces: fondo {estilo} en {len(mapa)} fotos")
        print(f"  guardadas {len(mapa)} fotos (lote {lote})", flush=True)
        lote, entradas, mapa, errores = lote + 1, [], {}, {}

    for fid in mias:
        t0 = time.time()
        try:
            datos = gh("GET", f"/contents/{dir_fotos}{fid}.jpg?ref={rama}", raw=True)
            fix = mascaras.get(fid)
            masc = gh("GET", f"/contents/{dir_fotos}{fix['m']}.png?ref={rama}", raw=True) if fix else None
            ped = gh("GET", f"/contents/{dir_fotos}{fix['e']}.png?ref={rama}", raw=True) if fix and fix.get("e") else None
            w, t, asp, mpng = procesar(datos, estilo, masc, fix, ped)
            nw, nt = hashlib.sha1(w).hexdigest()[:32], hashlib.sha1(t).hexdigest()[:32]
            entradas.append({"path": f"{dir_fotos}{nw}.jpg", "mode": "100644", "type": "blob", "sha": blob(w)})
            entradas.append({"path": f"{dir_fotos}{nt}.jpg", "mode": "100644", "type": "blob", "sha": blob(t)})
            mid = hashlib.sha1(mpng).hexdigest()[:32]
            entradas.append({"path": f"{dir_fotos}{mid}.png", "mode": "100644", "type": "blob", "sha": blob(mpng)})
            mapa[fid] = {"w": nw, "t": nt, "a": asp, "m": mid}
            print(f"  {fid}: listo en {time.time() - t0:.1f} s", flush=True)
        except Exception as e:  # una foto mala no detiene las demás
            errores[fid] = str(e)[:200] or "error"
            print(f"  {fid}: ERROR {e}", flush=True)
        n += 1
        if n % 3 == 0:
            subir_lote()
    subir_lote()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--prueba":  # uso local: fondos.py --prueba estilo entrada.jpg salida.jpg
        # fondos.py --prueba estilo entrada.jpg salida.jpg [mascara.png [pinceladas.png borde]]
        masc = open(sys.argv[5], "rb").read() if len(sys.argv) > 5 and os.path.exists(sys.argv[5]) else None
        ed = open(sys.argv[6], "rb").read() if len(sys.argv) > 6 and os.path.exists(sys.argv[6]) else None
        fix = {"d": float(sys.argv[7]) if len(sys.argv) > 7 else 0} if masc and (ed or len(sys.argv) > 7) else None
        w, _, _, m = procesar(open(sys.argv[3], "rb").read(), sys.argv[2], masc, fix, ed)
        open(sys.argv[4], "wb").write(w)
        if len(sys.argv) > 5 and not masc:
            open(sys.argv[5], "wb").write(m)
    else:
        main()
