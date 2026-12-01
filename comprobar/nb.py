"""Lo que necesitan los comprobadores para preguntar a NetBox (Módulo 6).

Usan pynetbox con el token del laboratorio (el que crea el override de la
lección 6.2) o el que pongas en NETBOX_TOKEN. Solo leen.
"""

import os

import pynetbox
import pytest

URL = os.environ.get("NETBOX_URL", "http://localhost:8000")
TOKEN = os.environ.get("NETBOX_TOKEN", "nbt_sedelab00001.0123456789abcdef0123456789abcdef01234567")


def api():
    nb = pynetbox.api(URL, token=TOKEN)
    try:
        nb.status()
    except Exception as e:  # noqa: BLE001 (cualquier fallo de conexión o de token)
        pytest.exit(
            f"NetBox no contesta en {URL} con tu token ({type(e).__name__}).\n"
            "¿Está levantado? En la carpeta de netbox-docker: docker compose up -d\n"
            "La primera vez tarda unos minutos en arrancar.",
            returncode=2,
        )
    return nb


def interfaces_con_ip(nb, dispositivo: str) -> dict[str, dict]:
    """{interfaz: {'descripcion', 'ips', 'tags'}} de un dispositivo, sin las de gestión."""
    disp = nb.dcim.devices.get(name=dispositivo)
    if not disp:
        return {}
    salida = {}
    for i in nb.dcim.interfaces.filter(device_id=disp.id):
        if i.mgmt_only:
            continue
        ips = sorted(ip.address for ip in nb.ipam.ip_addresses.filter(interface_id=i.id))
        salida[i.name] = {"descripcion": i.description, "ips": ips, "tags": sorted(t.name for t in i.tags)}
    return salida
