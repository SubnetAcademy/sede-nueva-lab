"""Lab 4C · Un cambio con vuelta atrás: la ventana de cambios de R1.

    uv run pytest comprobar/test_lab4c.py

Mira tu script (que existe, que deja un registro con logging y que no lleva la
contraseña), lo que ha quedado en R1 (los checkpoints, su historia de commits y
la configuración) y tu registro. No ejecuta tu script: un comprobador nunca
cambia la red, así que lo lanzas tú antes.
"""

import ast
import re

import pytest

from comprobar import srl

SCRIPT = srl.RAIZ / "scripts" / "cambio_seguro.py"
REGISTRO = srl.RAIZ / "registro" / "cambios.log"

CAMBIOS = ("CHG-101", "CHG-102")
DESCRIPCION = "Enlace con la central (R2), circuito CN-4471"
NEXT_HOP = "/network-instance[name=default]/next-hop-groups/group[name=hacia-central]/nexthop[index=1]/ip-address"

# Una línea del registro: fecha y hora, el nivel y, en algún sitio, el número del cambio.
LINEA = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}\S*\s.*\b(DEBUG|INFO|WARNING|ERROR|CRITICAL)\b")


def test_script_en_el_repositorio():
    assert SCRIPT.is_file(), "No encuentro scripts/cambio_seguro.py en tu repositorio"


def test_script_usa_logging():
    if not SCRIPT.is_file():
        pytest.fail("No encuentro scripts/cambio_seguro.py en tu repositorio")
    try:
        arbol = ast.parse(SCRIPT.read_text())
    except SyntaxError as e:
        pytest.fail(f"scripts/cambio_seguro.py tiene un error de sintaxis en la línea {e.lineno}: {e.msg}")
    importa = any(
        (isinstance(n, ast.Import) and any(a.name == "logging" for a in n.names))
        or (isinstance(n, ast.ImportFrom) and n.module == "logging")
        for n in ast.walk(arbol)
    )
    assert importa, "scripts/cambio_seguro.py no importa logging: el registro de este lab se hace con logging"


def test_sin_contrasena_en_el_script_ni_en_el_registro():
    if not SCRIPT.is_file():
        pytest.fail("No encuentro scripts/cambio_seguro.py en tu repositorio")
    con_clave = [p.relative_to(srl.RAIZ).as_posix() for p in (SCRIPT, REGISTRO) if p.is_file() and srl.CLAVE in p.read_text()]
    assert not con_clave, (
        f"La contraseña está escrita en {', '.join(con_clave)}. El script la lee de SEDE_CLAVE, "
        "y el registro nunca la apunta"
    )


def _checkpoints() -> list[str]:
    datos = srl.get("r1", "/system/configuration/checkpoint[id=*]") or {}
    return [c.get("name", "") for c in datos.get("checkpoint", [])]


@pytest.mark.parametrize("cambio", CAMBIOS)
def test_copia_antes_del_cambio(cambio):
    assert f"antes-{cambio}" in _checkpoints(), (
        f"R1 no tiene ningún checkpoint llamado antes-{cambio}: la copia se hace antes de cada cambio, con "
        f"tools system configuration generate-checkpoint name antes-{cambio}"
    )


def _commits(cambio: str) -> list[dict]:
    """Los commits de R1 cuyo comentario lleva el número del cambio."""
    datos = srl.get("r1", "/system/configuration/commit[id=*]") or {}
    return [c for c in datos.get("commit", []) if cambio in c.get("comment", "")]


@pytest.mark.parametrize("cambio", CAMBIOS)
def test_cada_cambio_llega_a_r1(cambio):
    assert _commits(cambio), (
        f"En la historia de commits de R1 no hay ninguno con {cambio} en el comentario. "
        f'Cada cambio se aplica con commit confirmed ... comment "{cambio}"; ¿has ejecutado tu script?'
    )


def test_chg_101_se_queda():
    tiene = srl.descripcion("r1", "ethernet-1/1")
    assert tiene == DESCRIPCION, (
        f"CHG-101 debería haberse quedado: ethernet-1/1 de R1 tiene la descripción «{tiene or 'ninguna'}» "
        f"y no «{DESCRIPCION}»"
    )


def test_chg_102_vuelve_atras():
    commits = _commits("CHG-102")
    if not commits:
        pytest.fail("CHG-102 no ha llegado a aplicarse en R1, así que no se ha comprobado que rompe la red")
    next_hop = srl.get("r1", NEXT_HOP, "running")
    assert next_hop == "10.0.12.2", (
        f"El next-hop hacia la central es {next_hop}: CHG-102 sigue en R1. Tu comprobación posterior tenía "
        "que ver que pc1 ya no llega a srv1 y volver atrás"
    )


def test_pc1_llega_a_srv1():
    assert srl.hasta_que(lambda: srl.ping("r1", "192.168.20.10", origen="192.168.10.1")), (
        "Desde la LAN de la sede no se llega a srv1: la ventana de cambios tenía que dejar la sede funcionando"
    )


def _registro() -> list[str]:
    if not REGISTRO.is_file():
        pytest.fail("No encuentro registro/cambios.log: el script deja ahí, con logging, lo que hace")
    return [linea for linea in REGISTRO.read_text(encoding="utf-8").splitlines() if LINEA.match(linea)]


@pytest.mark.parametrize("cambio", CAMBIOS)
def test_registro_de_cada_cambio(cambio):
    lineas = [linea for linea in _registro() if cambio in linea]
    assert len(lineas) >= 3, (
        f"El registro tiene {len(lineas)} líneas de {cambio}, con su fecha y hora y su nivel. Apunta cada "
        "paso: la comprobación previa, la copia, el cambio, la comprobación posterior y cómo acaba"
    )


def test_registro_avisa_de_la_vuelta_atras():
    avisos = [linea for linea in _registro() if "CHG-102" in linea and re.search(r"\b(WARNING|ERROR)\b", linea)]
    assert avisos, (
        "En el registro no hay ningún WARNING ni ERROR de CHG-102. Volver atrás no es algo normal: "
        "apúntalo con log.warning (o log.error), para que destaque al leerlo"
    )
