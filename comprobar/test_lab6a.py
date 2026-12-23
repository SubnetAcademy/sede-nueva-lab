"""Lab 6A · La sede en NetBox: cargada desde datos/sede.yml, sin duplicados.

    uv run pytest comprobar/test_lab6a.py
"""

# Solo mira NetBox o tu repositorio: la sede puede estar apagada.
NECESITA_ROUTERS = False

import pytest

from comprobar import nb as nbx

ROUTERS = {
    "r1": {
        "sitio": "sede-nueva",
        "gestion": "172.20.30.11/24",
        "interfaces": {
            "ethernet-1/1": ("10.0.12.1/30", "ospf-punto-a-punto"),
            "ethernet-1/2": ("192.168.10.1/24", "ospf-pasiva"),
            "system0": ("10.255.0.1/32", "ospf-pasiva"),
        },
        "prueba_ping": {"origen": "192.168.10.1", "destino": "192.168.20.10"},
    },
    "r2": {
        "sitio": "central",
        "gestion": "172.20.30.12/24",
        "interfaces": {
            "ethernet-1/1": ("10.0.12.2/30", "ospf-punto-a-punto"),
            "ethernet-1/2": ("192.168.20.1/24", "ospf-pasiva"),
            "system0": ("10.255.0.2/32", "ospf-pasiva"),
        },
        "prueba_ping": {"origen": "192.168.20.1", "destino": "192.168.10.10"},
    },
}
PREFIJOS = ["172.20.30.0/24", "10.0.12.0/30", "192.168.10.0/24", "192.168.20.0/24", "10.255.0.0/24"]


@pytest.fixture(scope="module")
def nb():
    return nbx.api()


@pytest.mark.parametrize("slug", ["sede-nueva", "central"])
def test_sitio(nb, slug):
    assert nb.dcim.sites.get(slug=slug), f"No existe el sitio con slug '{slug}'"


@pytest.mark.parametrize("router", ROUTERS)
def test_router_con_su_sitio_rol_y_plataforma(nb, router):
    d = nb.dcim.devices.get(name=router)
    assert d, f"No existe el dispositivo '{router}'"
    assert d.site.slug == ROUTERS[router]["sitio"], f"{router} está en el sitio '{d.site.slug}'"
    assert d.role and d.role.slug == "router", f"{router} no tiene el rol 'router'"
    assert d.platform and d.platform.slug == "sr-linux", f"{router} no tiene la plataforma 'sr-linux'"


@pytest.mark.parametrize("router", ROUTERS)
def test_ip_de_gestion_principal(nb, router):
    d = nb.dcim.devices.get(name=router)
    assert d and d.primary_ip4, f"{router} no tiene IP principal (primary_ip4): sin ella, Ansible no sabrá dónde conectarse"
    assert d.primary_ip4.address == ROUTERS[router]["gestion"], f"La IP principal de {router} es {d.primary_ip4.address}"


@pytest.mark.parametrize("router", ROUTERS)
def test_la_gestion_esta_marcada(nb, router):
    d = nb.dcim.devices.get(name=router)
    gestion = nb.dcim.interfaces.get(device_id=d.id, name="mgmt0") if d else None
    assert gestion, f"{router} no tiene la interfaz mgmt0 en NetBox"
    assert gestion.mgmt_only, (
        f"mgmt0 de {router} no está marcada como de gestión (mgmt_only). En el Lab 6B, tu plantilla la "
        "trataría como una interfaz más y podrías perder el acceso al router"
    )


@pytest.mark.parametrize(
    "router,interfaz",
    [(r, i) for r, datos in ROUTERS.items() for i in datos["interfaces"]],
)
def test_interfaz_con_su_ip_y_etiqueta(nb, router, interfaz):
    ip, etiqueta = ROUTERS[router]["interfaces"][interfaz]
    tiene = nbx.interfaces_con_ip(nb, router).get(interfaz)
    assert tiene, f"{router} no tiene la interfaz {interfaz} en NetBox"
    assert tiene["ips"] == [ip], f"{router} {interfaz} tiene {tiene['ips'] or 'ninguna IP'}, y debería tener {ip}"
    assert etiqueta in tiene["tags"], f"{router} {interfaz} no tiene la etiqueta {etiqueta} (tiene: {tiene['tags']})"


@pytest.mark.parametrize("prefijo", PREFIJOS)
def test_prefijo(nb, prefijo):
    encontrados = list(nb.ipam.prefixes.filter(prefix=prefijo))
    assert len(encontrados) == 1, f"El prefijo {prefijo} aparece {len(encontrados)} veces en NetBox"


@pytest.mark.parametrize("router", ROUTERS)
def test_datos_de_la_prueba_de_ping(nb, router):
    d = nb.dcim.devices.get(name=router)
    contexto = (d.local_context_data or {}) if d else {}
    assert contexto.get("prueba_ping") == ROUTERS[router]["prueba_ping"], (
        f"{router}: el contexto local (local_context_data) no tiene prueba_ping como en los datos"
    )

