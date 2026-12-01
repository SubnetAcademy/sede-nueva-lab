"""Lab 5B · Deriva de configuración: la sede, otra vez como dicen los datos.

Parte del Lab 5A y de herramientas/deriva_lab5b.py. Además de lo del 5A (que
se vuelve a comprobar entero), mira que no quede rastro de los cambios a mano.

    uv run pytest comprobar/test_lab5b.py
"""

from comprobar import srl
from comprobar.test_lab5a import *  # noqa: F401,F403  (lo del 5A tiene que seguir en pie)


def test_r1_sin_la_direccion_de_pruebas():
    tiene = srl.ipv4_de("r1", "ethernet-1/2.0")
    assert "192.168.99.1/24" not in tiene, (
        "R1 sigue teniendo 192.168.99.1/24 en la LAN de la sede. ¿Tu playbook usa update? "
        "update añade y cambia, pero nunca quita lo que no está en tus datos"
    )


def test_r2_sin_la_ruta_temporal():
    rutas = srl.get("r2", "/network-instance[name=default]/static-routes", "running")
    grupos = srl.get("r2", "/network-instance[name=default]/next-hop-groups", "running")
    assert not rutas, "R2 sigue teniendo la ruta estática 'temporal' hacia 192.168.10.0/24"
    assert not grupos, "R2 sigue teniendo el next-hop-group 'temporal', aunque ya no lo use ninguna ruta"


def test_r2_con_la_descripcion_de_los_datos():
    tiene = srl.descripcion("r2", "ethernet-1/2")
    assert tiene == "LAN de la central", f"La descripción de ethernet-1/2 en R2 es '{tiene}', no la de los datos"
