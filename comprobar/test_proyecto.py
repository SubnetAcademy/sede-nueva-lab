"""Proyecto final · La sede nueva abre: el encargo, de NetBox a la red, por el flujo completo.

    uv run pytest comprobar/test_proyecto.py
"""

import ast
import json
import os
import shutil
import subprocess
import sys

import jinja2
import pytest
import yaml

from comprobar import nb as nbx
from comprobar import srl
from comprobar.test_lab5a import *  # noqa: F401,F403  (lo que ya funcionaba sigue funcionando)

RAIZ = srl.RAIZ
NTP = ["192.168.20.10"]
PLANTILLA = RAIZ / "roles" / "sede_router" / "templates" / "router.yml.j2"
DATOS = RAIZ / "tests" / "datos" / "r1.json"


@pytest.fixture(scope="module")
def nb():
    return nbx.api()


# --- NetBox: el encargo, en la fuente de la verdad -------------------------------

def test_lan_de_servidores_en_netbox(nb):
    i = nbx.interfaces_con_ip(nb, "r2").get("ethernet-1/3")
    assert i, "En NetBox, R2 no tiene la interfaz ethernet-1/3"
    assert i["ips"] == ["192.168.21.1/24"], f"ethernet-1/3 de R2 tiene {i['ips'] or 'ninguna IP'} en NetBox"
    assert "ospf-pasiva" in i["tags"], "ethernet-1/3 de R2 no está marcada como ospf-pasiva"
    assert i["descripcion"] == "LAN de servidores", f"La descripción de ethernet-1/3 de R2 es '{i['descripcion']}'"


def test_prefijo_de_la_lan_de_servidores(nb):
    assert list(nb.ipam.prefixes.filter(prefix="192.168.21.0/24")), "Falta el prefijo 192.168.21.0/24"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_ntp_desde_un_contexto_de_configuracion(nb, router):
    d = nb.dcim.devices.get(name=router)
    assert (d.config_context or {}).get("ntp_servidores") == NTP, (
        f"{router}: su contexto de configuración no tiene ntp_servidores: {NTP}"
    )
    assert "ntp_servidores" not in (d.local_context_data or {}), (
        f"{router}: ntp_servidores está en su contexto local. El encargo pide un contexto común "
        "a todos los routers, no uno por equipo"
    )


# --- La red: el encargo, desplegado --------------------------------------------

def test_lan_de_servidores_en_r2():
    assert srl.ipv4_de("r2", "ethernet-1/3.0") == ["192.168.21.1/24"], "R2 no tiene 192.168.21.1/24 en ethernet-1/3.0"
    assert "ethernet-1/3.0" in srl.interfaces_de("r2"), "En R2, ethernet-1/3.0 no está en la network-instance default"
    ospf = srl.get(
        "r2",
        "/network-instance[name=default]/protocols/ospf/instance[name=main]/area[area-id=0.0.0.0]"
        "/interface[interface-name=ethernet-1/3.0]",
        "running",
    )
    assert ospf and ospf.get("passive") is True, "En R2, ethernet-1/3.0 no está en OSPF como pasiva"


@pytest.mark.parametrize("router", ["r1", "r2"])
def test_ntp_en_el_router(router):
    ntp = srl.get(router, "/system/ntp", "running") or {}
    servidores = [s["address"] for s in ntp.get("server", [])]
    assert servidores == NTP, f"{router}: servidores NTP {servidores or 'ninguno'}"
    assert ntp.get("network-instance") == "default", f"{router}: NTP no usa la network-instance default"
    assert ntp.get("admin-state") == "enable", f"{router}: NTP no está activado"


# --- Tu proyecto: tests y flujo --------------------------------------------------

def _generar(datos: dict) -> dict:
    """Lo que genera tu plantilla con unos datos, procesada como en tus tests de la plantilla
    (y como Ansible: una variable que no existe es un error): {camino: valor}."""
    entorno = jinja2.Environment(trim_blocks=True, undefined=jinja2.StrictUndefined)
    entorno.filters["to_json"] = json.dumps
    cambios = yaml.safe_load(entorno.from_string(PLANTILLA.read_text()).render(**datos))
    return {c.get("path"): c.get("value") for c in cambios or [] if isinstance(c, dict)}


def _lo_de_ntp(cambios: dict) -> dict:
    """Lo que toca NTP en unos cambios: los caminos con ntp y, en los demás, las claves
    con ntp dentro de su valor (un cambio sobre /system que lleve ntp también cuenta)."""
    encontrado = {}

    def busca(nodo, donde):
        if isinstance(nodo, dict):
            for clave, valor in nodo.items():
                if "ntp" in str(clave).lower():
                    encontrado[f"{donde}/{clave}"] = valor
                else:
                    busca(valor, f"{donde}/{clave}")
        elif isinstance(nodo, list):
            for valor in nodo:
                busca(valor, donde)

    for camino, valor in cambios.items():
        if "ntp" in str(camino).lower():
            encontrado[str(camino)] = valor
        else:
            busca(valor, str(camino))
    return encontrado


def test_la_plantilla_genera_ntp_solo_si_hay_servidores():
    assert PLANTILLA.is_file() and DATOS.is_file(), "No encuentro la plantilla del rol o tests/datos/r1.json"
    datos = json.loads(DATOS.read_text())
    errores = (jinja2.TemplateError, yaml.YAMLError, ValueError, TypeError, AttributeError)

    try:
        con = _generar({**datos, "ntp_servidores": NTP})
    except errores as e:
        pytest.fail(f"Con ntp_servidores en los datos de ejemplo, la plantilla no se puede procesar: {e}")
    de_ntp = _lo_de_ntp(con)
    assert de_ntp and NTP[0] in json.dumps(de_ntp), (
        f"Con ntp_servidores: {NTP} en los datos, la plantilla no genera la configuración de NTP"
    )

    sin_ntp = {clave: valor for clave, valor in datos.items() if clave != "ntp_servidores"}
    try:
        sin = _generar(sin_ntp)
    except errores as e:
        pytest.fail(
            f"Sin ntp_servidores en los datos, la plantilla no se puede procesar ({e}). Un router sin NTP "
            "en NetBox haría fallar el despliegue: el bloque de NTP va dentro de un if"
        )
    tocan = list(_lo_de_ntp(sin))
    assert not tocan, (
        f"Sin ntp_servidores en los datos, la plantilla sigue generando {', '.join(tocan)}. Si un router "
        "no tiene NTP en NetBox, la plantilla no debe tocar su NTP"
    )


def _tests_que_usan_ntp(ruta) -> tuple[list[str], list[str]]:
    """(los tests del fichero que recoge pytest, los que usan NTP en su código).

    Cuenta el código del test, no sus comentarios ni su docstring: un test de NTP
    tiene que leer, generar o comparar algo de NTP."""
    entorno = {**os.environ, "NETBOX_TOKEN": nbx.TOKEN}
    salida = subprocess.run(
        # -o addopts= quita el -v de pyproject.toml: con -q, pytest da un test por línea.
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-o", "addopts=", "-p", "no:cacheprovider", str(ruta)],
        cwd=RAIZ, capture_output=True, text=True, timeout=120, env=entorno,
    )
    recogidos = sorted({linea.split("::")[-1].split("[")[0] for linea in salida.stdout.splitlines() if "::" in linea})
    usan = []
    for nodo in ast.walk(ast.parse(ruta.read_text())):
        if not isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)) or nodo.name not in recogidos:
            continue
        cuerpo = nodo.body
        if cuerpo and isinstance(cuerpo[0], ast.Expr) and isinstance(cuerpo[0].value, ast.Constant):
            cuerpo = cuerpo[1:]  # sin el docstring
        piezas = [*cuerpo, *nodo.decorator_list, nodo.args]
        textos = [
            str(getattr(n, campo))
            for pieza in piezas
            for n in ast.walk(pieza)
            for campo in ("id", "attr", "arg", "value")
            if isinstance(getattr(n, campo, None), str)
        ]
        if any("ntp" in t.lower() for t in textos):
            usan.append(nodo.name)
    return recogidos, usan


@pytest.mark.parametrize("fichero", ["test_datos.py", "test_plantillas.py", "test_estado.py"])
def test_tus_tests_cubren_ntp(fichero):
    ruta = RAIZ / "tests" / fichero
    assert ruta.is_file(), f"No encuentro tests/{fichero}"
    recogidos, usan = _tests_que_usan_ntp(ruta)
    assert recogidos, f"pytest no encuentra ningún test en tests/{fichero}"
    assert usan, (
        f"Ningún test de tests/{fichero} comprueba NTP: ninguno lee, genera o compara ntp en su código "
        "(un comentario no cuenta)"
    )


def test_todos_tus_tests_pasan():
    entorno = {**os.environ, "NETBOX_TOKEN": nbx.TOKEN}
    salida = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=no", "tests"],
        cwd=RAIZ, capture_output=True, text=True, timeout=300, env=entorno,
    )
    pasan = salida.returncode == 0
    final = "\n".join(salida.stdout.strip().splitlines()[-8:])
    assert pasan, "Tus tests no pasan:\n" + final


def _ci_en_verde(pr: dict) -> bool:
    """¿Pasaron todos los checks del último commit del pull request?"""
    checks = pr.get("statusCheckRollup") or []
    return bool(checks) and all(
        (c.get("conclusion") or c.get("state") or "").upper() in {"SUCCESS", "NEUTRAL", "SKIPPED"} for c in checks
    )


def _anade_ntp_a_la_plantilla(numero: int) -> bool:
    """¿Añade ese pull request alguna línea con ntp a la plantilla del rol? (El del Lab 7C, no)."""
    salida = subprocess.run(
        ["gh", "pr", "diff", str(numero), "--color", "never"], cwd=RAIZ, capture_output=True, text=True, timeout=60
    )
    assert salida.returncode == 0, f"gh pr diff {numero} ha fallado: {salida.stderr.strip()[:300]}"
    en_la_plantilla = False
    for linea in salida.stdout.splitlines():
        if linea.startswith("diff --git "):
            en_la_plantilla = linea.endswith(" b/roles/sede_router/templates/router.yml.j2")
        elif en_la_plantilla and linea.startswith("+") and not linea.startswith("+++") and "ntp" in linea.lower():
            return True
    return False


def test_el_cambio_entro_por_un_pull_request():
    if not shutil.which("gh"):
        pytest.fail(
            "No encuentro gh, y este test mira tu repositorio en GitHub. Instálalo y conéctalo con "
            "gh auth login (lección 4.4)",
            pytrace=False,
        )
    salida = subprocess.run(
        ["gh", "pr", "list", "--state", "merged", "--limit", "50", "--json", "number,files,statusCheckRollup"],
        cwd=RAIZ, capture_output=True, text=True, timeout=60,
    )
    assert salida.returncode == 0, f"gh pr list ha fallado: {salida.stderr.strip()[:300]}"
    con_todo = [
        pr
        for pr in json.loads(salida.stdout)
        if {"roles/sede_router/templates/router.yml.j2", "tests/test_plantillas.py"}
        <= {f["path"] for f in pr.get("files", [])}
        and _anade_ntp_a_la_plantilla(pr["number"])
    ]
    assert con_todo, (
        "No encuentro ningún pull request fusionado que añada NTP a la plantilla del rol y cambie a la vez "
        "tests/test_plantillas.py (el del banner del Lab 7C no cuenta)"
    )
    assert any(_ci_en_verde(pr) for pr in con_todo), (
        f"El pull request #{con_todo[0]['number']} cambia la plantilla y sus tests, pero se fusionó sin el "
        "CI en verde. Fusiona solo cuando todos sus checks hayan pasado"
    )
