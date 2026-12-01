"""Lab 5A · OSPF en la sede: interfaces, loopbacks y OSPF desplegados con Ansible.

    uv run pytest comprobar/test_lab5a.py
"""

import pytest

from comprobar import srl

SEDE = {
    "r1": {
        "router_id": "10.255.0.1",
        "subinterfaces": {"ethernet-1/1.0": "10.0.12.1/30", "ethernet-1/2.0": "192.168.10.1/24"},
        "lan_remota": "192.168.20.0/24",
    },
    "r2": {
        "router_id": "10.255.0.2",
        "subinterfaces": {"ethernet-1/1.0": "10.0.12.2/30", "ethernet-1/2.0": "192.168.20.1/24"},
        "lan_remota": "192.168.10.0/24",
    },
}
OTRO = {"r1": "r2", "r2": "r1"}


@pytest.mark.parametrize(
    "router,subinterfaz",
    [(r, s) for r, d in SEDE.items() for s in d["subinterfaces"]],
)
def test_direccion_de_cada_subinterfaz(router, subinterfaz):
    esperada = SEDE[router]["subinterfaces"][subinterfaz]
    tiene = srl.ipv4_de(router, subinterfaz)
    assert tiene == [esperada], f"{router} {subinterfaz} debería tener solo {esperada} y tiene {tiene or 'nada'}"


@pytest.mark.parametrize("router", SEDE)
def test_loopback_system0(router):
    esperada = f"{SEDE[router]['router_id']}/32"
    tiene = srl.ipv4_de(router, "system0.0")
    assert tiene == [esperada], f"{router}: system0.0 debería tener {esperada} y tiene {tiene or 'nada'}"


@pytest.mark.parametrize("router", SEDE)
def test_vecino_ospf_en_full(router):
    assert srl.ospf_configurado(router), f"{router} no tiene configurada la instancia OSPF 'main' en la network-instance default"
    otro = SEDE[OTRO[router]]["router_id"]
    vecinos = srl.hasta_que(lambda: srl.vecinos_ospf(router).get(otro) == "full" and srl.vecinos_ospf(router), 30)
    estado = (vecinos or {}).get(otro, "sin vecino")
    assert estado == "full", f"{router}: el vecino OSPF {otro} por ethernet-1/1.0 está en '{estado}', no en full"


@pytest.mark.parametrize("router", SEDE)
def test_rutas_aprendidas_por_ospf(router):
    remota = SEDE[router]["lan_remota"]
    loopback = f"{SEDE[OTRO[router]]['router_id']}/32"
    assert srl.ospf_configurado(router), f"{router} no tiene configurada la instancia OSPF 'main'"
    srl.hasta_que(lambda: srl.rutas(router).get(remota) == "ospfv2", 30)
    tabla = srl.rutas(router)
    for prefijo in (remota, loopback):
        assert tabla.get(prefijo) == "ospfv2", (
            f"{router} no aprende {prefijo} por OSPF (tiene: {tabla.get(prefijo, 'ninguna')})"
        )


@pytest.mark.parametrize("router", SEDE)
def test_sin_rutas_estaticas(router):
    estaticas = [p for p, tipo in srl.rutas(router).items() if tipo == "static"]
    assert not estaticas, f"{router} tiene rutas estáticas ({', '.join(estaticas)}): en este laboratorio todo va por OSPF"


def test_pc1_llega_a_srv1():
    assert srl.ospf_configurado("r1") and srl.ospf_configurado("r2"), "Sin OSPF en los dos routers, la sede no llega a la central"
    assert srl.hasta_que(lambda: srl.ping("r1", "192.168.20.10", origen="192.168.10.1"), 30), (
        "La LAN de la sede no llega a srv1 (192.168.20.10)"
    )


def test_loopbacks_se_ven():
    assert srl.ipv4_de("r1", "system0.0"), "R1 no tiene loopback (system0.0)"
    assert srl.hasta_que(lambda: srl.ping("r1", "10.255.0.2", origen="10.255.0.1")), (
        "La loopback de R1 no llega a la de R2: ¿están las system0.0 en OSPF?"
    )


@pytest.mark.parametrize("router", SEDE)
def test_configuracion_guardada(router):
    guardada = SEDE[router]["router_id"] in srl.startup(router)
    assert guardada, (
        f"La configuración de {router} no está guardada. En el playbook, save_when: changed "
        "(o, a mano, save startup)"
    )
