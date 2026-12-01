"""Tu entorno, listo para la Parte 2: Python, la red levantada y los routers contestando.

    uv run pytest comprobar/test_entorno.py
"""

import shutil
import sys

import pytest

from comprobar import srl


def test_python_es_el_del_proyecto():
    assert sys.version_info[:2] == (3, 14), (
        f"Estás usando Python {sys.version.split()[0]}. Ejecuta los comprobadores con uv run, "
        "que usa el Python 3.14 del proyecto"
    )


@pytest.mark.parametrize("programa", ["docker", "containerlab", "git"])
def test_herramienta_instalada(programa):
    assert shutil.which(programa), f"No encuentro {programa}: repasa la lección 4.4"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_router_contesta_por_su_api(router):
    version = srl.get(router, "/system/information/version")
    assert version and version.startswith("v26.7"), f"{router} responde, pero con una versión inesperada: {version}"


@pytest.mark.parametrize("router,vecino", [("r1", "r2"), ("r2", "r1")])
def test_cable_entre_los_routers(router, vecino):
    # LLDP viene activado: cada router ve al otro por ethernet-1/1 si el cable existe.
    datos = srl.get(router, "/system/lldp/interface[name=ethernet-1/1]/neighbor") or {}
    nombres = [n.get("system-name") for n in datos.get("neighbor", [])]
    assert vecino in nombres, f"{router} no ve a {vecino} por ethernet-1/1: ¿has levantado la red con sede.clab.yml?"
