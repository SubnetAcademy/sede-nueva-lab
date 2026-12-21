"""Lab 7B · El pipeline: un pull request que el CI rechaza y que se arregla hasta que pasa.

Mira tu repositorio y, con gh, lo que ha pasado en GitHub.

    uv run pytest comprobar/test_lab7b.py
"""

# Solo mira NetBox o tu repositorio: la sede puede estar apagada.
NECESITA_ROUTERS = False

import json
import shutil
import subprocess
import sys

import pytest
import yaml

from comprobar import srl

RAIZ = srl.RAIZ


def _gh(*argumentos):
    if not shutil.which("gh"):
        pytest.fail(
            "No encuentro gh, y este test mira tu repositorio en GitHub. Instálalo y conéctalo con "
            "gh auth login (lección 4.4)",
            pytrace=False,
        )
    salida = subprocess.run(["gh", *argumentos], cwd=RAIZ, capture_output=True, text=True, timeout=60)
    assert salida.returncode == 0, f"gh {' '.join(argumentos)} ha fallado: {salida.stderr.strip()[:300]}"
    return salida.stdout


def _workflows():
    for fichero in sorted((RAIZ / ".github" / "workflows").glob("*.y*ml")):
        yield fichero, yaml.safe_load(fichero.read_text()) or {}


def _disparadores(wf):
    # YAML lee la clave "on" como el booleano True.
    on = wf.get("on", wf.get(True, {}))
    return set(on) if isinstance(on, (dict, list)) else {on}


def test_hay_un_workflow_para_los_pull_requests():
    con_pr = [f.name for f, wf in _workflows() if "pull_request" in _disparadores(wf)]
    assert con_pr, "No hay ningún workflow en .github/workflows/ que se ejecute en pull_request"


def test_el_workflow_pasa_lint_y_tests_de_plantilla():
    ordenes = " ".join(
        str(paso.get("run", ""))
        for _, wf in _workflows()
        if "pull_request" in _disparadores(wf)
        for job in (wf.get("jobs") or {}).values()
        for paso in job.get("steps", [])
    )
    assert "ansible-lint" in ordenes, "El workflow de los pull requests no ejecuta ansible-lint"
    assert "pytest" in ordenes and "test_plantillas" in ordenes, (
        "El workflow de los pull requests no ejecuta tests/test_plantillas.py"
    )


def test_tus_tests_de_plantilla_pasan():
    fichero = RAIZ / "tests" / "test_plantillas.py"
    assert fichero.is_file(), "No existe tests/test_plantillas.py"
    salida = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=no", str(fichero)],
        cwd=RAIZ, capture_output=True, text=True, timeout=120,
    )
    pasan = salida.returncode == 0
    final = "\n".join(salida.stdout.strip().splitlines()[-5:])
    assert pasan, "Tus tests de plantilla no pasan:\n" + final
    assert " passed" in final and int(final.split(" passed")[0].split()[-1]) >= 5, (
        "tests/test_plantillas.py debería tener al menos cinco tests"
    )


def test_la_clave_del_vault_es_un_secreto():
    assert "VAULT_PASS" in _gh("secret", "list"), "El repositorio no tiene el secreto VAULT_PASS"


def test_un_pull_request_en_rojo_y_luego_en_verde():
    ejecuciones = json.loads(
        _gh("run", "list", "--event", "pull_request", "--limit", "100",
            "--json", "headBranch,conclusion,createdAt")
    )
    por_rama = {}
    for e in sorted(ejecuciones, key=lambda e: e["createdAt"]):
        por_rama.setdefault(e["headBranch"], []).append(e["conclusion"])
    buenas = [
        rama for rama, resultados in por_rama.items()
        if "failure" in resultados and "success" in resultados[resultados.index("failure") + 1:]
    ]
    assert buenas, (
        "No encuentro ninguna rama con un pull request cuyo CI falle y después pase. "
        f"Ramas con pull requests: {sorted(por_rama) or 'ninguna'}"
    )
