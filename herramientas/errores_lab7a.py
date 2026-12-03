"""Lab 7A · Datos con errores en NetBox.

Simula lo que pasa cuando varias personas editan la fuente de la verdad: tres
errores pequeños, de los que no se ven a simple vista en la web, y que un
despliegue llevaría a la red sin rechistar. Parte del NetBox del Lab 6B.

No te dice cuáles son: encontrarlos con tests es el laboratorio.

    uv run python herramientas/errores_lab7a.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from comprobar import nb as nbx  # noqa: E402


def interfaz(nb, router, nombre):
    disp = nb.dcim.devices.get(name=router)
    return nb.dcim.interfaces.get(device_id=disp.id, name=nombre) if disp else None


def main() -> int:
    nb = nbx.api()
    enlace_r2 = interfaz(nb, "r2", "ethernet-1/1")
    lan_r2 = interfaz(nb, "r2", "ethernet-1/2")
    loopback_r1 = interfaz(nb, "r1", "system0")
    if not (enlace_r2 and lan_r2 and loopback_r1):
        print("La sede no está completa en NetBox: haz antes los labs 6A y 6B.")
        return 1

    # 1. El extremo de R2 del enlace, con una IP de otra /30.
    ip = nb.ipam.ip_addresses.get(address="10.0.12.2/30")
    if ip:
        ip.address = "10.0.12.6/30"
        ip.save()

    # 2. Una segunda IP en la LAN de la central, dentro de la LAN de la sede.
    if not nb.ipam.ip_addresses.get(address="192.168.10.200/24"):
        nb.ipam.ip_addresses.create(
            address="192.168.10.200/24", assigned_object_type="dcim.interface", assigned_object_id=lan_r2.id
        )

    # 3. La loopback de R1, sin su etiqueta de OSPF.
    loopback_r1.tags = []
    loopback_r1.save()

    print("Alguien ha editado NetBox. Antes de desplegar nada, escribe tus tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
