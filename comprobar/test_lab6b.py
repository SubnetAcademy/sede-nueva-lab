"""Lab 6B · Desplegar desde NetBox: la red es lo que dice NetBox.

    uv run pytest comprobar/test_lab6b.py
"""

import configparser

import pytest
import yaml

from comprobar import nb as nbx
from comprobar import srl
from comprobar.test_lab5a import *  # noqa: F401,F403  (la sede sigue funcionando como en el 5A)


@pytest.fixture(scope="module")
def nb():
    return nbx.api()


def test_el_inventario_sale_de_netbox():
    cfg = configparser.ConfigParser()
    cfg.read(srl.RAIZ / "ansible.cfg")
    inventario = cfg.get("defaults", "inventory", fallback="")
    fichero = srl.RAIZ / inventario
    contenido = fichero.read_text() if fichero.is_file() else ""
    assert "netbox.netbox.nb_inventory" in contenido, (
        f"El inventario de ansible.cfg ({inventario or 'ninguno'}) no es el plugin de NetBox"
    )


def test_los_datos_ya_no_estan_en_host_vars():
    sueltos = []
    for f in (srl.RAIZ / "inventario").rglob("host_vars/*.y*ml"):
        datos = yaml.safe_load(f.read_text()) or {}
        if isinstance(datos, dict) and "interfaces" in datos:
            sueltos.append(str(f.relative_to(srl.RAIZ)))
    assert not sueltos, f"Siguen definidas interfaces en {', '.join(sueltos)}: ganan a lo que dice NetBox"


def test_lan_de_invitados_en_netbox(nb):
    i = nbx.interfaces_con_ip(nb, "r1").get("ethernet-1/3")
    assert i, "En NetBox, R1 no tiene la interfaz ethernet-1/3"
    assert i["ips"] == ["192.168.11.1/24"], f"ethernet-1/3 de R1 tiene {i['ips'] or 'ninguna IP'} en NetBox"
    assert "ospf-pasiva" in i["tags"], "ethernet-1/3 de R1 no está marcada como ospf-pasiva en NetBox"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_el_router_coincide_con_netbox(nb, router):
    for nombre, esperado in nbx.interfaces_con_ip(nb, router).items():
        tiene = srl.ipv4_de(router, f"{nombre}.0")
        assert tiene == esperado["ips"], f"{router} {nombre}: NetBox dice {esperado['ips']} y el router tiene {tiene}"
        descripcion = srl.descripcion(router, nombre) or ""
        assert descripcion == esperado["descripcion"], (
            f"{router} {nombre}: la descripción en NetBox es '{esperado['descripcion']}' y en el router '{descripcion}'"
        )


def test_lan_de_invitados_en_ospf():
    datos = srl.get(
        "r1",
        "/network-instance[name=default]/protocols/ospf/instance[name=main]/area[area-id=0.0.0.0]"
        "/interface[interface-name=ethernet-1/3.0]",
        "running",
    )
    assert datos and datos.get("passive") is True, "En R1, ethernet-1/3.0 no está en OSPF como pasiva"
