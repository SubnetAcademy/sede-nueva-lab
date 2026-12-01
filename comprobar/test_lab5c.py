"""Lab 5C · A roles: el mismo despliegue, ordenado en un rol, con el secreto en vault y sin avisos de ansible-lint.

    uv run pytest comprobar/test_lab5c.py
"""

import configparser
import subprocess
import sys
from pathlib import Path

from comprobar import srl
from comprobar.test_lab5a import *  # noqa: F401,F403  (la red tiene que seguir como en el 5A)

RAIZ = srl.RAIZ
# Lo que no es tuyo o no es de Ansible: aquí no se buscan secretos.
FUERA = {".venv", "collections", ".git", "comprobar", "herramientas", ".ansible"}
CLAVE_POR_DEFECTO = "NokiaSrl1!"


def _ficheros_del_proyecto():
    for ruta in RAIZ.rglob("*"):
        partes = ruta.relative_to(RAIZ).parts
        if ruta.is_file() and not (FUERA & set(partes)) and not partes[0].startswith("clab-"):
            yield ruta


def _cifrado(ruta: Path) -> bool:
    try:
        return ruta.read_text(errors="ignore").startswith("$ANSIBLE_VAULT;")
    except OSError:
        return False


def test_hay_un_rol_con_tareas():
    roles = [p.parent.parent.name for p in RAIZ.glob("roles/*/tasks/main.yml")]
    assert roles, "No hay ningún rol: falta roles/<nombre>/tasks/main.yml"


def test_algun_playbook_usa_el_rol():
    roles = {p.parent.parent.name for p in RAIZ.glob("roles/*/tasks/main.yml")}
    playbooks = list(RAIZ.glob("playbooks/*.yml")) + list(RAIZ.glob("playbooks/*.yaml"))
    usa = [p.name for p in playbooks if any(r in p.read_text() for r in roles)]
    assert usa, "Ningún playbook de playbooks/ usa tu rol (roles: o include_role)"


def test_la_clave_esta_en_un_fichero_cifrado():
    cifrados = [p for p in (RAIZ / "inventario").rglob("*") if p.is_file() and _cifrado(p)]
    assert cifrados, "No hay ningún fichero cifrado con ansible-vault en inventario/"


def test_ninguna_clave_en_claro():
    en_claro = [
        str(p.relative_to(RAIZ))
        for p in _ficheros_del_proyecto()
        if p.suffix in {".yml", ".yaml", ".j2", ".cfg", ".ini", ".json"}
        and not _cifrado(p)
        and CLAVE_POR_DEFECTO in p.read_text(errors="ignore")
    ]
    assert not en_claro, f"La contraseña de los routers está en claro en: {', '.join(en_claro)}"


def test_la_clave_del_vault_no_va_a_git():
    cfg = configparser.ConfigParser()
    cfg.read(RAIZ / "ansible.cfg")
    fichero = cfg.get("defaults", "vault_password_file", fallback=None)
    if not fichero:
        return  # la pides con --ask-vault-pass: no hay fichero que proteger
    ignorado = subprocess.run(["git", "check-ignore", "-q", fichero], cwd=RAIZ).returncode == 0
    assert ignorado, f"{fichero} guarda la clave del vault y no está en .gitignore: acabaría en GitHub"


def test_ansible_lint_sin_avisos():
    lint = Path(sys.executable).parent / "ansible-lint"
    salida = subprocess.run([str(lint)], cwd=RAIZ, capture_output=True, text=True, timeout=300)
    resumen = (salida.stdout + salida.stderr).strip().splitlines()[-12:]
    assert salida.returncode == 0, "ansible-lint encuentra problemas:\n" + "\n".join(resumen)
