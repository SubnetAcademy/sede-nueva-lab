"""Lab 7A · Tests de datos: tus tests encuentran los errores y NetBox queda arreglado.

    uv run pytest comprobar/test_lab7a.py
"""

# Solo mira NetBox o tu repositorio: la sede puede estar apagada.
NECESITA_ROUTERS = False

import os
import subprocess
import sys

import pytest

from comprobar import nb as nbx
from comprobar import srl

TUS_TESTS = srl.RAIZ / "tests" / "test_datos.py"


@pytest.fixture(scope="module")
def nb():
    return nbx.api()


def _pytest(*argumentos):
    entorno = {**os.environ, "NETBOX_TOKEN": nbx.TOKEN}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *argumentos],
        cwd=srl.RAIZ, capture_output=True, text=True, timeout=300, env=entorno,
    )


def test_tienes_tests_de_datos():
    assert TUS_TESTS.is_file(), "No existe tests/test_datos.py"
    recogidos = _pytest("--collect-only", str(TUS_TESTS))
    tests = [l for l in recogidos.stdout.splitlines() if l.strip().startswith("<Function test_")]
    assert len(tests) >= 4, f"tests/test_datos.py tiene {len(tests)} tests; hacen falta al menos 4"


def test_tus_tests_pasan_con_los_datos_arreglados():
    salida = _pytest("-q", "--tb=no", str(TUS_TESTS))
    pasan = salida.returncode == 0
    final = "\n".join((salida.stdout + salida.stderr).strip().splitlines()[-8:])
    assert pasan, "Tus tests de datos no pasan:\n" + final


def test_el_enlace_de_r2_vuelve_a_su_subred(nb):
    ips = nbx.interfaces_con_ip(nb, "r2").get("ethernet-1/1", {}).get("ips", [])
    assert ips == ["10.0.12.2/30"], f"ethernet-1/1 de R2 tiene {ips} en NetBox"


def test_sin_la_ip_que_solapa_las_lan(nb):
    assert not nb.ipam.ip_addresses.get(address="192.168.10.200/24"), (
        "Sigue existiendo 192.168.10.200/24, dentro de la LAN de la sede"
    )


def test_la_loopback_de_r1_tiene_su_modo_ospf(nb):
    tags = nbx.interfaces_con_ip(nb, "r1").get("system0", {}).get("tags", [])
    assert tags == ["ospf-pasiva"], f"system0 de R1 tiene las etiquetas {tags}"


def test_la_lan_de_invitados_tiene_su_prefijo(nb):
    assert list(nb.ipam.prefixes.filter(prefix="192.168.11.0/24")), "Falta el prefijo 192.168.11.0/24 en NetBox"
