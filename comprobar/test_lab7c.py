"""Lab 7C · Una propuesta de un asistente: el banner, revisado con los controles del curso.

    uv run pytest comprobar/test_lab7c.py

Mira NetBox (el texto del banner, en un contexto de configuración), los routers (el
banner, y el resto de /system intacto: SSH, API, AAA), tu proyecto (la plantilla no
reemplaza /system entero, sin la opción inventada, sin secretos en claro y con
ansible-lint sin avisos) y tus tests de la plantilla: el del banner tiene que fallar
si los datos no traen banner.
"""

import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import jinja2
import pytest
import yaml

from comprobar import srl
from comprobar.test_lab5c import (  # noqa: F401  (secretos y calidad, como en el 5C)
    test_ansible_lint_sin_avisos,
    test_la_clave_esta_en_un_fichero_cifrado,
    test_ninguna_clave_en_claro,
)
from comprobar.test_lab6b import *  # noqa: F401,F403  (la red sale de NetBox y funciona, como en el 6B)

RAIZ = srl.RAIZ
ROUTERS = ["r1", "r2"]
BANNER = "Acceso solo para personal autorizado. Todo lo que hagas en este equipo queda registrado."


def _tareas_de_los_roles():
    def recorre(nodo):
        if isinstance(nodo, dict):
            yield nodo
            for valor in nodo.values():
                yield from recorre(valor)
        elif isinstance(nodo, list):
            for valor in nodo:
                yield from recorre(valor)

    for ruta in list(RAIZ.glob("roles/*/tasks/*.yml")) + list(RAIZ.glob("roles/*/handlers/*.yml")):
        try:
            yield from recorre(yaml.safe_load(ruta.read_text()))
        except (OSError, yaml.YAMLError):
            continue


def _tests_de_la_plantilla(raiz: Path, informe: Path) -> dict[str, str]:
    """Ejecuta tests/test_plantillas.py de un proyecto: {nombre del test: 'ok' | 'fallo' | 'saltado' | 'sin dato'}.

    'sin dato' es un KeyError al buscar banner_inicio en los datos de ejemplo: el test se ha roto
    antes de comprobar nada, así que no cuenta como un fallo.
    """
    subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_plantillas.py", "-q", "-p", "no:cacheprovider",
         f"--junitxml={informe}"],
        cwd=raiz, capture_output=True, text=True, timeout=180,
    )
    if not informe.is_file():
        return {}
    resultados = {}
    for caso in ET.parse(informe).iter("testcase"):
        fallo = caso.find("failure")
        if fallo is None:
            fallo = caso.find("error")
        if fallo is not None:
            sin_dato = "KeyError: 'banner_inicio'" in (fallo.get("message") or "")
            resultados[caso.get("name")] = "sin dato" if sin_dato else "fallo"
        elif caso.find("skipped") is not None:
            resultados[caso.get("name")] = "saltado"
        else:
            resultados[caso.get("name")] = "ok"
    return resultados


# --- NetBox: el texto, una vez y para todos ---------------------------------------

@pytest.mark.parametrize("router", ROUTERS)
def test_el_banner_sale_de_un_contexto_de_configuracion(nb, router):
    d = nb.dcim.devices.get(name=router)
    assert (d.config_context or {}).get("banner_inicio") == BANNER, (
        f"{router}: su contexto de configuración no tiene banner_inicio con el texto del enunciado"
    )
    assert "banner_inicio" not in (d.local_context_data or {}), (
        f"{router}: banner_inicio está en su contexto local. Es el mismo texto para todos: "
        "va en un contexto de configuración, una sola vez"
    )


# --- La red: el banner, y nada más de /system -------------------------------------

@pytest.mark.parametrize("router", ROUTERS)
def test_el_banner_en_el_router(nb, router):
    esperado = (nb.dcim.devices.get(name=router).config_context or {}).get("banner_inicio")
    tiene = (srl.get(router, "/system/banner", "running") or {}).get("login-banner")
    assert tiene == esperado, f"{router}: el banner de inicio es {tiene!r} y NetBox dice {esperado!r}"


@pytest.mark.parametrize("router", ROUTERS)
def test_el_resto_de_system_sigue_ahi(router):
    ssh = srl.get(router, "/system/ssh-server[name=mgmt]", "running") or {}
    falta = [
        nombre
        for nombre, camino in [
            ("la API (json-rpc-server)", "/system/json-rpc-server"),
            ("los usuarios (aaa)", "/system/aaa"),
            ("LLDP", "/system/lldp"),
        ]
        if not srl.get(router, camino, "running")
    ]
    if not ssh:
        falta.insert(0, "el servidor SSH de gestión")
    assert not falta, (
        f"A {router} le falta {', '.join(falta)} en /system. ¿Se desplegó un replace sobre /system "
        "entero? Vuelve a un checkpoint de antes y despliega solo /system/banner"
    )


# --- Tu proyecto: lo que no debía entrar ------------------------------------------

def test_sin_opciones_que_no_existen():
    con_backup = [
        t.get("name", "?")
        for t in _tareas_de_los_roles()
        if any(isinstance(t.get(m), dict) and "backup" in t[m]
               for m in ("nokia.srlinux.config", "nokia.srlinux.get", "nokia.srlinux.cli"))
    ]
    assert not con_backup, (
        f"La tarea «{con_backup[0]}» usa backup con un módulo de nokia.srlinux, que no tiene esa opción "
        "(la tiene cisco.ios.ios_config). La copia ya la hace tu checkpoint"
    )


def test_la_plantilla_no_reemplaza_system_entero():
    plantilla = RAIZ / "roles" / "sede_router" / "templates" / "router.yml.j2"
    datos = RAIZ / "tests" / "datos" / "r1.json"
    assert plantilla.is_file() and datos.is_file(), "No encuentro la plantilla del rol o tests/datos/r1.json"
    entorno = jinja2.Environment(trim_blocks=True)
    entorno.filters["to_json"] = json.dumps
    try:
        cambios = yaml.safe_load(entorno.from_string(plantilla.read_text()).render(**json.loads(datos.read_text())))
    except (jinja2.TemplateError, yaml.YAMLError, ValueError) as e:
        pytest.fail(f"La plantilla no se puede procesar con tests/datos/r1.json: {e}")
    caminos = [c.get("path") for c in cambios or [] if isinstance(c, dict)]
    assert "/system" not in caminos, (
        "La plantilla genera un cambio sobre /system entero. Con replace, se borraría todo lo que no está "
        "en tus datos: la gestión, el SSH y la API. El banner va en /system/banner"
    )


def test_tu_test_del_banner_falla_sin_banner(tmp_path):
    assert (RAIZ / "tests" / "test_plantillas.py").is_file(), "No encuentro tests/test_plantillas.py (Lab 7B)"
    con = _tests_de_la_plantilla(RAIZ, tmp_path / "con.xml")
    del_banner = [n for n in con if "banner" in n.lower()]
    assert del_banner, "En tests/test_plantillas.py no hay ningún test con banner en el nombre"
    rojos = [n for n, e in con.items() if e != "ok"]
    assert not rojos, f"Tus tests de la plantilla no pasan todos: {', '.join(rojos)}"

    copia = tmp_path / "proyecto"
    shutil.copytree(RAIZ / "tests", copia / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(RAIZ / "roles", copia / "roles")
    for f in (copia / "tests" / "datos").glob("*.json"):
        datos = json.loads(f.read_text())
        if isinstance(datos, dict):
            datos.pop("banner_inicio", None)
            f.write_text(json.dumps(datos))
    sin = _tests_de_la_plantilla(copia, tmp_path / "sin.xml")

    assert any(sin.get(n) == "fallo" for n in del_banner), (
        "Sin banner_inicio en los datos de ejemplo, tus tests del banner siguen en verde: no comprueban "
        "que la plantilla lo genere. Un test tiene que poder fallar (un KeyError por no encontrar "
        "banner_inicio en los datos no cuenta: ahí el test se rompe antes de comprobar nada)"
    )
    otros = [n for n, e in sin.items() if "banner" not in n.lower() and e != "ok"]
    assert not otros, (
        f"Sin banner_inicio en los datos, fallan también {', '.join(otros)}. Si un router no tiene banner "
        "en NetBox, la plantilla tiene que generar lo demás igual y no tocar el banner"
    )
