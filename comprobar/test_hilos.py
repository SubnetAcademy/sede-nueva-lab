"""Lección 4.7 · Muchos equipos a la vez: tu inventario, con hilos.

    export SEDE_CLAVE='NokiaSrl1!'
    uv run pytest comprobar/test_hilos.py

Mira que scripts/inventario_hilos.py usa concurrent.futures, lo ejecuta y compara
cada línea con lo que dice el router por su API, y comprueba que r3 (que no existe)
da su línea de error sin parar a los demás. Para la velocidad, mide en el momento lo
que tardaría en serie: tu inventario del Lab 4B (scripts/inventario.py, con r1 y r2)
más lo que tarda en fallar una conexión a r3. Con hilos tiene que quedarse por debajo
del 75 % de eso; si no, repite la medición una vez antes de suspender.
"""

import ast
import os
import socket
import subprocess
import sys
import time

import pytest

from comprobar import srl

SCRIPTS = srl.RAIZ / "scripts"
HILOS = SCRIPTS / "inventario_hilos.py"
EN_SERIE = SCRIPTS / "inventario.py"
R3 = "172.20.30.13"  # está en la lista de routers del script, pero no existe
MARGEN = 0.75


def _ejecuta(script) -> tuple[dict[str, list[str]], float]:
    """Ejecuta un script de inventario y devuelve sus líneas por router y cuánto ha tardado."""
    # Tu script lee la contraseña de SEDE_CLAVE; se la pasamos aquí por si no la has
    # exportado, y sin teclado, para que un getpass no se quede esperando.
    entorno = {**os.environ, "SEDE_USUARIO": srl.USUARIO, "SEDE_CLAVE": srl.CLAVE}
    inicio = time.monotonic()
    try:
        salida = subprocess.run(
            [sys.executable, str(script)],
            cwd=srl.RAIZ,
            env=entorno,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"scripts/{script.name} no ha terminado en 3 minutos")
    duracion = time.monotonic() - inicio
    if salida.returncode != 0:
        pytest.fail(f"scripts/{script.name} ha terminado con un error:\n{salida.stderr[-2000:]}")
    filas = {}
    for linea in salida.stdout.splitlines():
        campos = [c.strip() for c in linea.split(";")]
        if len(campos) == 4:
            filas[campos[0].lower()] = campos
    return filas, duracion


@pytest.fixture(scope="module")
def con_hilos():
    if not HILOS.is_file():
        pytest.fail("No encuentro scripts/inventario_hilos.py en tu repositorio")
    return _ejecuta(HILOS)


def test_script_en_el_repositorio():
    assert HILOS.is_file(), "No encuentro scripts/inventario_hilos.py en tu repositorio"


def test_usa_concurrent_futures():
    if not HILOS.is_file():
        pytest.fail("No encuentro scripts/inventario_hilos.py en tu repositorio")
    try:
        arbol = ast.parse(HILOS.read_text())
    except SyntaxError as e:
        pytest.fail(f"scripts/inventario_hilos.py tiene un error de sintaxis en la línea {e.lineno}: {e.msg}")
    importa = any(
        (isinstance(n, ast.Import) and any(a.name.startswith("concurrent.futures") for a in n.names))
        or (isinstance(n, ast.ImportFrom) and (n.module or "").startswith("concurrent.futures"))
        for n in ast.walk(arbol)
    )
    assert importa, "scripts/inventario_hilos.py no importa concurrent.futures: los hilos de esta lección salen de ahí"


def _verdad(router: str) -> tuple[str, str, list[str]]:
    """Modelo, versión e interfaces up (todas, también mgmt0) de un router, por JSON-RPC."""
    modelo = srl.get(router, "/platform/chassis/type")
    version = srl.get(router, "/system/information/version")
    estados = srl.get(router, "/interface[name=*]/oper-state") or {}
    interfaces = next(iter(estados.values()), [])
    return modelo, version, [i["name"] for i in interfaces if i.get("oper-state") == "up"]


@pytest.mark.parametrize("router", list(srl.ROUTERS))
def test_inventario_de_cada_router(con_hilos, router):
    filas, _ = con_hilos
    assert router in filas, (
        f"Tu inventario con hilos no tiene la línea de {router}. Cada router, en una línea: "
        "nombre;modelo;versión;interfaces up"
    )
    _, modelo, version, up = filas[router]
    modelo_real, version_real, up_real = _verdad(router)
    assert modelo == modelo_real, f"{router}: el modelo es {modelo_real} y tu inventario dice {modelo}"
    assert version == version_real.split("-")[0], (
        f"{router}: la versión es {version_real} y tu inventario dice {version or 'nada'}"
    )
    assert up == str(len(up_real)), (
        f"{router}: tiene {len(up_real)} interfaces up ({', '.join(up_real)}) y tu inventario dice {up}"
    )


def test_r3_da_error_sin_parar_a_los_demas(con_hilos):
    filas, _ = con_hilos
    assert "r3" in filas, (
        "Tu inventario no tiene la línea de r3. Está en la lista de routers (172.20.30.13) y no existe: "
        "su línea tiene que ser r3;ERROR;<la excepción>;"
    )
    assert filas["r3"][1] == "ERROR", f"r3 no existe, y tu inventario dice de él: {';'.join(filas['r3'])}"


def _r3_tarda() -> float:
    """Lo que tarda en fallar una conexión SSH a r3: lo que añade r3 a un inventario en serie."""
    inicio = time.monotonic()
    try:
        socket.create_connection((R3, 22), timeout=10).close()
    except OSError:
        pass
    return time.monotonic() - inicio


def test_mas_rapido_que_en_serie(con_hilos):
    if not EN_SERIE.is_file():
        pytest.fail("Para comparar hace falta tu inventario en serie del Lab 4B, scripts/inventario.py")
    _, con = con_hilos
    for intento in (1, 2):
        if intento == 2:  # una medición puede salir mal si el equipo está ocupado: se repite una vez
            _, con = _ejecuta(HILOS)
        _, en_serie = _ejecuta(EN_SERIE)
        r3 = _r3_tarda()
        limite = MARGEN * (en_serie + r3)
        if con < limite:
            return
    pytest.fail(
        f"Con hilos, tu inventario tarda {con:.1f} s. En serie tardaría {en_serie + r3:.1f} s: "
        f"{en_serie:.1f} s de scripts/inventario.py con r1 y r2, más {r3:.1f} s que tarda en fallar r3. "
        f"Con hilos debería quedarse por debajo del {MARGEN * 100:.0f} % de eso, {limite:.1f} s, y lo he medido dos "
        "veces. Con un hilo por router, el total es el del más lento: ¿se ejecutan de verdad a la vez?"
    )
