"""Antes de comprobar nada: ¿está la red levantada y contesta?

Los laboratorios que solo miran NetBox o tu repositorio (6A, 7A, 7B) lo
declaran con NECESITA_ROUTERS = False, y entonces la sede puede estar apagada.
"""

import pytest

from comprobar import srl


@pytest.fixture(scope="session", autouse=True)
def red_levantada(request):
    modulos = {item.module for item in request.session.items}
    if not any(getattr(m, "NECESITA_ROUTERS", True) for m in modulos):
        return
    caidos = [r for r in srl.ROUTERS if not srl.responde(r)]
    if caidos:
        pytest.exit(
            f"No contestan por JSON-RPC: {', '.join(caidos)}.\n"
            "¿Has levantado la red? Desde la carpeta del repositorio:\n"
            "    containerlab deploy -t sede.clab.yml\n"
            "Si acabas de levantarla, espera medio minuto: SR Linux tarda en arrancar.",
            returncode=2,
        )
