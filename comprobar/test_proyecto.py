"""Proyecto final · La sede nueva abre: el encargo, de NetBox a la red, por el flujo completo.

    uv run pytest comprobar/test_proyecto.py
"""

import json
import shutil
import subprocess
import sys

import pytest

from comprobar import nb as nbx
from comprobar import srl
from comprobar.test_lab5a import *  # noqa: F401,F403  (lo que ya funcionaba sigue funcionando)

RAIZ = srl.RAIZ
NTP = ["192.168.20.10"]


@pytest.fixture(scope="module")
def nb():
    return nbx.api()


# --- NetBox: el encargo, en la fuente de la verdad -------------------------------

def test_lan_de_servidores_en_netbox(nb):
    i = nbx.interfaces_con_ip(nb, "r2").get("ethernet-1/3")
    assert i, "En NetBox, R2 no tiene la interfaz ethernet-1/3"
    assert i["ips"] == ["192.168.21.1/24"], f"ethernet-1/3 de R2 tiene {i['ips'] or 'ninguna IP'} en NetBox"
    assert "ospf-pasiva" in i["tags"], "ethernet-1/3 de R2 no está marcada como ospf-pasiva"
    assert i["descripcion"] == "LAN de servidores", f"La descripción de ethernet-1/3 de R2 es '{i['descripcion']}'"


def test_prefijo_de_la_lan_de_servidores(nb):
    assert list(nb.ipam.prefixes.filter(prefix="192.168.21.0/24")), "Falta el prefijo 192.168.21.0/24"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_ntp_desde_un_contexto_de_configuracion(nb, router):
    d = nb.dcim.devices.get(name=router)
    assert (d.config_context or {}).get("ntp_servidores") == NTP, (
        f"{router}: su contexto de configuración no tiene ntp_servidores: {NTP}"
    )
    assert "ntp_servidores" not in (d.local_context_data or {}), (
        f"{router}: ntp_servidores está en su contexto local. El encargo pide un contexto común "
        "a todos los routers, no uno por equipo"
    )


# --- La red: el encargo, desplegado --------------------------------------------

def test_lan_de_servidores_en_r2():
    assert srl.ipv4_de("r2", "ethernet-1/3.0") == ["192.168.21.1/24"], "R2 no tiene 192.168.21.1/24 en ethernet-1/3.0"
    ospf = srl.get(
        "r2",
        "/network-instance[name=default]/protocols/ospf/instance[name=main]/area[area-id=0.0.0.0]"
        "/interface[interface-name=ethernet-1/3.0]",
        "running",
    )
    assert ospf and ospf.get("passive") is True, "En R2, ethernet-1/3.0 no está en OSPF como pasiva"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_ntp_en_el_router(router):
    ntp = srl.get(router, "/system/ntp", "running") or {}
    servidores = [s["address"] for s in ntp.get("server", [])]
    assert servidores == NTP, f"{router}: servidores NTP {servidores or 'ninguno'}"
    assert ntp.get("network-instance") == "default", f"{router}: NTP no usa la network-instance default"
    assert ntp.get("admin-state") == "enable", f"{router}: NTP no está activado"


# --- Tu proyecto: tests y flujo --------------------------------------------------

@pytest.mark.parametrize("fichero", ["test_plantillas.py", "test_estado.py"])
def test_tus_tests_cubren_ntp(fichero):
    ruta = RAIZ / "tests" / fichero
    assert ruta.is_file() and "ntp" in ruta.read_text().lower(), f"tests/{fichero} no comprueba NTP"


def test_todos_tus_tests_pasan():
    entorno = {**__import__("os").environ, "NETBOX_TOKEN": nbx.TOKEN}
    salida = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=no", "tests"],
        cwd=RAIZ, capture_output=True, text=True, timeout=300, env=entorno,
    )
    pasan = salida.returncode == 0
    final = "\n".join(salida.stdout.strip().splitlines()[-8:])
    assert pasan, "Tus tests no pasan:\n" + final


def test_el_cambio_entro_por_un_pull_request():
    if not shutil.which("gh"):
        pytest.skip("No encuentro gh: instálalo y conéctalo con gh auth login (lección 4.4)")
    salida = subprocess.run(
        ["gh", "pr", "list", "--state", "merged", "--limit", "50", "--json", "number,files"],
        cwd=RAIZ, capture_output=True, text=True, timeout=60,
    )
    assert salida.returncode == 0, f"gh pr list ha fallado: {salida.stderr.strip()[:300]}"
    con_todo = [
        pr["number"]
        for pr in json.loads(salida.stdout)
        if {"roles/sede_router/templates/router.yml.j2", "tests/test_plantillas.py"}
        <= {f["path"] for f in pr.get("files", [])}
    ]
    assert con_todo, (
        "No encuentro ningún pull request fusionado que cambie a la vez la plantilla del rol y "
        "tests/test_plantillas.py"
    )
