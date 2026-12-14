"""Lab 5D · Una ventana por tandas: router a router, con copia, vuelta atrás y guardado al final.

    uv run pytest comprobar/test_lab5d.py

No ejecuta tu playbook. Mira tu proyecto (serial, block con rescue y un handler que
guarda) y lo que ha quedado en la red tras la ventana: copias con nombre único, también
sin -e cambio; CHG-201 en los dos routers y guardado; CHG-202, deshecho en R1 sin llegar
a R2 y sin quedar en la configuración guardada; y los datos del repositorio, otra vez
iguales que la red.
"""

from datetime import datetime, timedelta

import pytest
import yaml

from comprobar import srl
from comprobar.test_lab5c import *  # noqa: F401,F403  (la red y el proyecto, como en el 5C)

RAIZ = srl.RAIZ
ENLACE, LAN = "ethernet-1/1", "ethernet-1/2"
CHG_201 = {
    "r1": "Enlace con la central (R2), circuito CN-4471",
    "r2": "Enlace con la sede (R1), circuito CN-4471",
}
CHG_202 = {"r1": "LAN de la sede, planta 2", "r2": "LAN de la central, planta 1"}
ERRATA = "192.168.100.1"


def _yaml(ruta):
    try:
        return yaml.safe_load(ruta.read_text())
    except (OSError, yaml.YAMLError):
        return None


def _recorre(nodo):
    """Todos los diccionarios de un YAML, a cualquier profundidad."""
    if isinstance(nodo, dict):
        yield nodo
        for valor in nodo.values():
            yield from _recorre(valor)
    elif isinstance(nodo, list):
        for valor in nodo:
            yield from _recorre(valor)


def _tareas_de_los_roles():
    for ruta in RAIZ.glob("roles/*/tasks/*.yml"):
        yield from _recorre(_yaml(ruta))


def _checkpoints(router: str) -> list[tuple[str, datetime]]:
    datos = srl.get(router, "/system/configuration/checkpoint[id=*]") or {}
    salida = []
    for c in datos.get("checkpoint", []):
        creado = c.get("created", "").replace("Z", "+00:00")
        try:
            salida.append((c.get("name", ""), datetime.fromisoformat(creado)))
        except ValueError:
            continue
    return salida


def _de(nombre: str, prefijo: str) -> bool:
    """antes-CHG-202 o antes-CHG-202-<fecha>: el nombre de la copia, con o sin lo que la hace única."""
    return nombre == prefijo or nombre.startswith(prefijo + "-")


def _ultimo(router: str, prefijo: str) -> datetime | None:
    fechas = [creado for n, creado in _checkpoints(router) if _de(n, prefijo)]
    return max(fechas) if fechas else None


def _ventana_hecha():
    """Lo que queda tras CHG-202 solo se mira si CHG-202 se ha desplegado."""
    if _ultimo("r1", "antes-CHG-202") is None:
        pytest.fail("Aún no has desplegado CHG-202 (R1 no tiene ningún checkpoint antes-CHG-202)")


def test_el_playbook_va_por_tandas():
    roles = {p.parent.parent.name for p in RAIZ.glob("roles/*/tasks/main.yml")}
    plays = [
        play
        for ruta in RAIZ.glob("playbooks/*.yml")
        for play in (_yaml(ruta) or [])
        if isinstance(play, dict)
        and any((r if isinstance(r, str) else (r or {}).get("role")) in roles for r in play.get("roles", []))
    ]
    assert plays, "Ningún playbook de playbooks/ usa tu rol"
    assert any("serial" in play for play in plays), (
        "El play que usa tu rol no tiene serial: sin él, Ansible cambia los dos routers a la vez"
    )


def test_el_rol_vuelve_atras_si_falla():
    con_rescue = [t for t in _tareas_de_los_roles() if "block" in t and "rescue" in t]
    assert con_rescue, (
        "Las tareas de tu rol no tienen ningún block con rescue: si la comprobación falla, nadie vuelve atrás"
    )


def test_guarda_un_handler_y_no_el_commit():
    handlers = [h for ruta in RAIZ.glob("roles/*/handlers/main.yml") for h in (_yaml(ruta) or [])]
    assert handlers, "Tu rol no tiene handlers: falta roles/<nombre>/handlers/main.yml"
    guardan = [
        t.get("name", "?")
        for t in _tareas_de_los_roles()
        if str((t.get("nokia.srlinux.config") or {}).get("save_when", "never")) in {"always", "changed"}
    ]
    assert not guardan, (
        f"La tarea «{guardan[0]}» guarda con save_when: así se guarda el cambio antes de comprobarlo. "
        "Guarda con el handler, que solo se ejecuta al final si todo ha ido bien"
    )


@pytest.mark.parametrize("router", list(srl.ROUTERS))
def test_cada_copia_con_su_nombre(router):
    nombres = [n for n, _ in _checkpoints(router) if n.startswith("antes-")]
    sin_numero = [n for n in nombres if _de(n, "antes-despliegue")]
    assert len(sin_numero) >= 2, (
        f"{router} tiene {len(sin_numero)} copias antes-despliegue y espero al menos dos: lanza el "
        "playbook dos veces sin -e cambio. Sin número de cambio, la copia se llama antes-despliegue"
    )
    repetidos = sorted({n for n in nombres if nombres.count(n) > 1})
    assert not repetidos, (
        f"{router} tiene varias copias con el mismo nombre ({', '.join(repetidos)}): si el rescue vuelve "
        "a una por su nombre, no sabes a cuál. Añade al nombre la fecha y la hora, fijadas con set_fact"
    )


@pytest.mark.parametrize("router", list(CHG_201))
def test_chg_201_en_los_dos(router):
    actual = srl.descripcion(router, ENLACE)
    assert actual == CHG_201[router], (
        f"La descripción de {ENLACE} en {router} es {actual!r} y CHG-201 la deja en {CHG_201[router]!r}"
    )


@pytest.mark.parametrize("router", list(CHG_201))
def test_chg_201_guardado(router):
    assert CHG_201[router] in srl.startup(router), (
        f"CHG-201 está en {router}, pero no en su configuración guardada: ¿se ha ejecutado el handler?"
    )


def test_copia_antes_de_chg_202_en_r1():
    assert _ultimo("r1", "antes-CHG-202"), (
        "R1 no tiene ningún checkpoint antes-CHG-202. Despliega CHG-202 con -e cambio=CHG-202: "
        "el rol crea antes-<cambio>-<fecha> antes de tocar nada"
    )


def test_r2_no_llega_a_empezar_chg_202():
    _ventana_hecha()
    en_r1 = _ultimo("r1", "antes-CHG-202")
    en_r2 = _ultimo("r2", "antes-CHG-202")
    # Un intento anterior, minutos antes, no cuenta: solo la última ventana.
    assert en_r2 is None or en_r2 < en_r1 - timedelta(seconds=30), (
        "R2 tiene un checkpoint antes-CHG-202 de la misma ventana que R1: el despliegue llegó a R2 "
        "aunque R1 había fallado. Con serial: 1, si R1 falla, R2 no empieza"
    )


@pytest.mark.parametrize("router", list(CHG_202))
def test_chg_202_no_se_queda(router):
    _ventana_hecha()
    actual = srl.descripcion(router, LAN)
    assert actual != CHG_202[router], (
        f"{router} tiene la descripción de CHG-202 en {LAN}: ese cambio tenía que deshacerse (R1) "
        "o no llegar (R2)"
    )


def test_r1_arrancaria_bien():
    _ventana_hecha()
    guardada = srl.startup("r1")
    assert ERRATA not in guardada and CHG_202["r1"] not in guardada, (
        "La configuración guardada de R1 tiene CHG-202, con la errata: si R1 se reinicia, arranca con "
        "la LAN rota. Se guardó antes de comprobar (o con force_handlers)"
    )


@pytest.mark.parametrize("router", list(srl.ROUTERS))
def test_los_datos_dicen_lo_mismo_que_la_red(router):
    _ventana_hecha()
    datos = _yaml(RAIZ / "inventario" / "host_vars" / f"{router}.yml") or {}
    for interfaz in datos.get("interfaces", []):
        nombre = interfaz.get("name")
        assert interfaz.get("description") == srl.descripcion(router, nombre), (
            f"En host_vars/{router}.yml, {nombre} dice {interfaz.get('description')!r} y el router, "
            f"{srl.descripcion(router, nombre)!r}. CHG-202 se deshizo en la red: deshazlo también en Git"
        )
        assert interfaz.get("ipv4") in srl.ipv4_de(router, f"{nombre}.0"), (
            f"En host_vars/{router}.yml, {nombre} tiene {interfaz.get('ipv4')} y el router, "
            f"{', '.join(srl.ipv4_de(router, f'{nombre}.0')) or 'nada'}. Deshaz CHG-202 también en Git"
        )
