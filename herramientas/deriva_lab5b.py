"""Lab 5B · Alguien ha tocado la sede a mano.

Simula lo que pasa en cualquier red con el tiempo: cambios hechos desde la CLI,
"solo un momento", que nadie apunta. Aplica tres por JSON-RPC, en un commit por
router, sobre la sede del Lab 5A:

- R1: una segunda dirección en la LAN de la sede, de una prueba que nadie quitó.
- R2: una ruta estática "temporal" hacia la LAN de la sede.
- R2: la descripción de su LAN, cambiada.

No te dice más: encontrarlos es el laboratorio.

    uv run python herramientas/deriva_lab5b.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from comprobar import srl  # noqa: E402

CAMBIOS = {
    "r1": [
        {
            "action": "update",
            "path": "/interface[name=ethernet-1/2]/subinterface[index=0]/ipv4/address[ip-prefix=192.168.99.1/24]",
            "value": {},
        },
    ],
    "r2": [
        {
            "action": "update",
            "path": "/network-instance[name=default]/next-hop-groups/group[name=temporal]",
            "value": {"nexthop": [{"index": 1, "ip-address": "10.0.12.1"}]},
        },
        {
            "action": "update",
            "path": "/network-instance[name=default]/static-routes/route[prefix=192.168.10.0/24]",
            "value": {"next-hop-group": "temporal"},
        },
        {
            "action": "update",
            "path": "/interface[name=ethernet-1/2]/description",
            "value": "LAN central (cambiado a mano, no tocar)",
        },
    ],
}


def main() -> int:
    for router in srl.ROUTERS:
        if not srl.ospf_configurado(router):
            print(f"{router} no tiene OSPF: haz antes el Lab 5A (este laboratorio parte de él).")
            return 1
    for router, cambios in CAMBIOS.items():
        srl.set_(router, cambios)
        print(f"{router}: hecho.")
    print("Alguien ha tocado la sede a mano. Ahora te toca a ti.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
