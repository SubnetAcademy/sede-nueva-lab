"""Lab 4B · Del simulador al equipo real: tu inventario con Netmiko y un cambio por NETCONF.

    export SEDE_CLAVE='NokiaSrl1!'
    uv run pytest comprobar/test_lab4b.py

Mira tu repositorio (las dependencias y los dos scripts, cada uno con su
biblioteca), ejecuta tu inventario y compara lo que escribe con lo que dice cada
router, y pregunta a los routers por las descripciones que tu script ha cambiado.
"""

import ast
import os
import re
import subprocess
import sys
import tomllib

import pytest

from comprobar import srl

SCRIPTS = srl.RAIZ / "scripts"

DESCRIPCIONES = {
    "r1": {"ethernet-1/1": "Hacia R2 por ethernet-1/1", "ethernet-1/2": "LAN de la sede: pc1"},
    "r2": {"ethernet-1/1": "Hacia R1 por ethernet-1/1", "ethernet-1/2": "LAN de la central: srv1"},
}


def _dependencias() -> list[str]:
    """Los nombres de los paquetes de [project] dependencies, sin versión."""
    datos = tomllib.loads((srl.RAIZ / "pyproject.toml").read_text())
    return [re.split(r"[<>=!~ \[;]", d, maxsplit=1)[0].lower() for d in datos["project"]["dependencies"]]


@pytest.mark.parametrize("paquete", ["netmiko", "ncclient"])
def test_dependencia_del_proyecto(paquete):
    assert paquete in _dependencias(), (
        f"{paquete} no está en las dependencias de pyproject.toml: añádelo con uv add {paquete}"
    )
    assert f'name = "{paquete}"' in (srl.RAIZ / "uv.lock").read_text(), (
        f"{paquete} está en pyproject.toml pero no en uv.lock: ejecuta uv lock (uv add hace las dos cosas)"
    )


@pytest.mark.parametrize("script", ["inventario.py", "descripciones.py"])
def test_script_en_el_repositorio(script):
    assert (SCRIPTS / script).is_file(), f"No encuentro scripts/{script} en tu repositorio"


def _importa(script: str, paquete: str) -> bool:
    """Si el script importa el paquete: import x, import x.y o from x... import ..."""
    try:
        arbol = ast.parse((SCRIPTS / script).read_text())
    except SyntaxError as e:
        pytest.fail(f"scripts/{script} tiene un error de sintaxis en la línea {e.lineno}: {e.msg}")
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import) and any(a.name.split(".")[0] == paquete for a in nodo.names):
            return True
        if isinstance(nodo, ast.ImportFrom) and (nodo.module or "").split(".")[0] == paquete:
            return True
    return False


@pytest.mark.parametrize(
    "script,paquete,para_que",
    [
        ("inventario.py", "netmiko", "el inventario de este lab se hace con Netmiko"),
        ("descripciones.py", "ncclient", "las descripciones de este lab se cambian por NETCONF, con ncclient"),
    ],
    ids=["inventario.py", "descripciones.py"],
)
def test_script_usa_su_biblioteca(script, paquete, para_que):
    if not (SCRIPTS / script).is_file():
        pytest.fail(f"No encuentro scripts/{script} en tu repositorio")
    assert _importa(script, paquete), f"scripts/{script} no importa {paquete}: {para_que}"


def test_sin_contrasenas_en_los_scripts():
    scripts = sorted(SCRIPTS.glob("*.py")) if SCRIPTS.is_dir() else []
    assert scripts, "Aún no hay ningún script en la carpeta scripts/ de tu repositorio"
    con_clave = [p.name for p in scripts if srl.CLAVE in p.read_text()]
    assert not con_clave, (
        f"La contraseña está escrita en {', '.join(con_clave)}. Ese fichero acaba en GitHub: "
        "léela de la variable de entorno SEDE_CLAVE"
    )


@pytest.fixture(scope="module")
def inventario() -> dict[str, list[str]]:
    """Ejecuta tu scripts/inventario.py una vez y devuelve sus líneas, por router."""
    script = SCRIPTS / "inventario.py"
    if not script.is_file():
        pytest.fail("No encuentro scripts/inventario.py en tu repositorio")
    # Tu script lee la contraseña de SEDE_CLAVE; se la pasamos aquí por si no la has
    # exportado, y sin teclado, para que un getpass no se quede esperando.
    entorno = {**os.environ, "SEDE_USUARIO": srl.USUARIO, "SEDE_CLAVE": srl.CLAVE}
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
        pytest.fail("scripts/inventario.py no ha terminado en 3 minutos")
    if salida.returncode != 0:
        pytest.fail(f"scripts/inventario.py ha terminado con un error:\n{salida.stderr[-2000:]}")
    filas = {}
    for linea in salida.stdout.splitlines():
        campos = [c.strip() for c in linea.split(";")]
        if len(campos) == 4:
            filas[campos[0].lower()] = campos
    return filas


def _verdad(router: str) -> tuple[str, str, list[str]]:
    """Modelo, versión e interfaces up (todas, también mgmt0) de un router, por JSON-RPC."""
    modelo = srl.get(router, "/platform/chassis/type")
    version = srl.get(router, "/system/information/version")
    estados = srl.get(router, "/interface[name=*]/oper-state") or {}
    interfaces = next(iter(estados.values()), [])
    return modelo, version, [i["name"] for i in interfaces if i.get("oper-state") == "up"]


@pytest.mark.parametrize("router", list(srl.ROUTERS))
def test_inventario_de_cada_router(inventario, router):
    assert router in inventario, (
        f"Tu inventario no tiene la línea de {router}. Cada router, en una línea: "
        "nombre;modelo;versión;interfaces up"
    )
    _, modelo, version, up = inventario[router]
    modelo_real, version_real, up_real = _verdad(router)
    assert modelo == modelo_real, f"{router}: el modelo es {modelo_real} y tu inventario dice {modelo}"
    # show version enseña v26.7.2; la API da también el número de build detrás
    # (v26.7.2-519-g94fbd638fa8), que no cuenta.
    assert version == version_real.split("-")[0], (
        f"{router}: la versión es {version_real} y tu inventario dice {version or 'nada'}"
    )
    assert up == str(len(up_real)), (
        f"{router}: tiene {len(up_real)} interfaces up ({', '.join(up_real)}) y tu inventario dice {up}. "
        "Cuentan todas las que show interface brief da como up, también mgmt0"
    )


@pytest.mark.parametrize(
    "router,interfaz",
    [(r, i) for r, interfaces in DESCRIPCIONES.items() for i in interfaces],
)
def test_descripcion_de_cada_puerto(router, interfaz):
    esperada = DESCRIPCIONES[router][interfaz]
    tiene = srl.descripcion(router, interfaz)
    assert tiene == esperada, (
        f"{router} {interfaz} debería tener la descripción «{esperada}» y tiene «{tiene or 'ninguna'}»"
    )
