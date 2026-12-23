"""Lab 4 · Primera topología: el enlace, las LAN y las rutas estáticas, a mano.

    uv run pytest comprobar/test_lab4.py
"""

import pytest

from comprobar import srl

ESPERADO = {
    "r1": {"ethernet-1/1.0": "10.0.12.1/30", "ethernet-1/2.0": "192.168.10.1/24"},
    "r2": {"ethernet-1/1.0": "10.0.12.2/30", "ethernet-1/2.0": "192.168.20.1/24"},
}


@pytest.mark.parametrize(
    "router,subinterfaz",
    [(r, s) for r, subs in ESPERADO.items() for s in subs],
)
def test_direccion_de_cada_subinterfaz(router, subinterfaz):
    esperada = ESPERADO[router][subinterfaz]
    tiene = srl.ipv4_de(router, subinterfaz)
    assert esperada in tiene, f"{router} {subinterfaz} debería tener {esperada} y tiene {tiene or 'nada'}"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_subinterfaces_en_la_instancia_default(router):
    tiene = srl.interfaces_de(router)
    faltan = [s for s in ESPERADO[router] if s not in tiene]
    assert not faltan, (
        f"En {router}, fuera de la network-instance default: {', '.join(faltan)}. "
        "Una subinterfaz que no está en ninguna tiene IP pero no enruta"
    )


def test_r1_llega_a_r2_por_el_enlace():
    assert srl.ipv4_de("r1", "ethernet-1/1.0"), "R1 aún no tiene dirección en ethernet-1/1.0"
    assert srl.hasta_que(lambda: srl.ping("r1", "10.0.12.2")), "R1 no hace ping a 10.0.12.2: revisa el enlace entre los dos routers"


@pytest.mark.parametrize("router,lan", [("r1", "192.168.20.0/24"), ("r2", "192.168.10.0/24")])
def test_ruta_estatica_hacia_la_otra_lan(router, lan):
    configurada = srl.get(router, "/network-instance[name=default]/static-routes", "running")
    assert configurada, f"{router} no tiene ninguna ruta estática configurada"
    srl.hasta_que(lambda: srl.rutas(router).get(lan) == "static")
    tabla = srl.rutas(router)
    assert tabla.get(lan) == "static", f"{router} no tiene una ruta estática activa hacia {lan} (tiene: {tabla.get(lan, 'ninguna')})"


def test_pc1_llega_a_srv1():
    assert srl.ipv4_de("r1", "ethernet-1/2.0"), "R1 aún no tiene dirección en la LAN de la sede (ethernet-1/2.0)"
    # Un ping desde R1 con origen en su IP de la LAN de la sede recorre el mismo
    # camino que el de pc1 a srv1: sale por R1, cruza el enlace y vuelve.
    assert srl.hasta_que(lambda: srl.ping("r1", "192.168.20.10", origen="192.168.10.1")), (
        "La LAN de la sede no llega a srv1 (192.168.20.10). Mira que R2 tenga la ruta de vuelta "
        "a 192.168.10.0/24 y que ethernet-1/2.0 esté up en los dos routers: si no lo está, "
        "show interface ethernet-1/2 dice por qué"
    )


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_configuracion_guardada(router):
    # Las dos direcciones del router y la red de la otra LAN, la de su ruta estática.
    otra_lan = {"r1": "192.168.20.0", "r2": "192.168.10.0"}[router]
    faltan = srl.sin_guardar(router, [ip.split("/")[0] for ip in ESPERADO[router].values()] + [otra_lan])
    assert not faltan, (
        f"En la configuración guardada de {router} no está {', '.join(faltan)}: si reinicias el router, "
        "lo pierdes. Cuando lo tengas todo, en su CLI: save startup"
    )
