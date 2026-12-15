"""Lab 4C · Un cambio con vuelta atrás: la ventana de cambios de R1.

    uv run pytest comprobar/test_lab4c.py

Mira tu script (que existe, que deja un registro con logging, que tira el borrador
y que no lleva la contraseña), lo que ha quedado en R1 (los checkpoints, anteriores
a cada commit; su historia de commits, con CHG-102 rechazado; y la configuración) y
tu registro. No ejecuta tu script: un comprobador nunca cambia la red, así que lo
lanzas tú antes.
"""

import ast
import re
from datetime import datetime

import pytest

from comprobar import srl

SCRIPT = srl.RAIZ / "scripts" / "cambio_seguro.py"
REGISTRO = srl.RAIZ / "registro" / "cambios.log"

CAMBIOS = ("CHG-101", "CHG-102")
DESCRIPCION = "Enlace con la central (R2), circuito CN-4471"
NEXT_HOP = "/network-instance[name=default]/next-hop-groups/group[name=hacia-central]/nexthop[index=1]/ip-address"

# Una línea del registro: fecha y hora, el nivel y, en algún sitio, el número del cambio.
LINEA = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}\S*\s.*\b(DEBUG|INFO|WARNING|ERROR|CRITICAL)\b")


def test_script_en_el_repositorio():
    assert SCRIPT.is_file(), "No encuentro scripts/cambio_seguro.py en tu repositorio"


def _arbol() -> ast.AST:
    if not SCRIPT.is_file():
        pytest.fail("No encuentro scripts/cambio_seguro.py en tu repositorio")
    try:
        return ast.parse(SCRIPT.read_text())
    except SyntaxError as e:
        pytest.fail(f"scripts/cambio_seguro.py tiene un error de sintaxis en la línea {e.lineno}: {e.msg}")


def test_script_usa_logging():
    arbol = _arbol()
    importa = any(
        (isinstance(n, ast.Import) and any(a.name == "logging" for a in n.names))
        or (isinstance(n, ast.ImportFrom) and n.module == "logging")
        for n in ast.walk(arbol)
    )
    assert importa, "scripts/cambio_seguro.py no importa logging: el registro de este lab se hace con logging"


def test_script_tira_el_borrador():
    """Tras un confirmed-reject, el borrador privado conserva el cambio rechazado: hay que tirarlo."""
    ordenes = [
        n.value for n in ast.walk(_arbol()) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]
    assert any(re.match(r"\s*discard\b", orden) for orden in ordenes), (
        "scripts/cambio_seguro.py no envía ningún discard. Al volver atrás, R1 deshace el cambio en la red, "
        "pero tu borrador privado lo conserva, y el próximo commit lo volvería a meter: discard now tras el "
        "rechazo (y discard stay antes de preparar cada cambio)"
    )


def test_sin_contrasena_en_el_script_ni_en_el_registro():
    if not SCRIPT.is_file():
        pytest.fail("No encuentro scripts/cambio_seguro.py en tu repositorio")
    con_clave = [p.relative_to(srl.RAIZ).as_posix() for p in (SCRIPT, REGISTRO) if p.is_file() and srl.CLAVE in p.read_text()]
    assert not con_clave, (
        f"La contraseña está escrita en {', '.join(con_clave)}. El script la lee de SEDE_CLAVE, "
        "y el registro nunca la apunta"
    )


def _fecha(texto: str) -> datetime | None:
    try:
        return datetime.fromisoformat((texto or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def _checkpoints() -> list[tuple[str, datetime]]:
    """Los checkpoints de R1, con su nombre y cuándo se crearon."""
    datos = srl.get("r1", "/system/configuration/checkpoint[id=*]") or {}
    salida = []
    for c in datos.get("checkpoint", []):
        creado = _fecha(c.get("created", ""))
        if creado:
            salida.append((c.get("name", ""), creado))
    return salida


def _commits(cambio: str) -> list[dict]:
    """Los commits de R1 cuyo comentario lleva el número del cambio."""
    datos = srl.get("r1", "/system/configuration/commit[id=*]") or {}
    return [c for c in datos.get("commit", []) if cambio in c.get("comment", "")]


def _fechas_de_commit(cambio: str) -> list[datetime]:
    """Cuándo empezó cada commit del cambio, del más antiguo al más reciente."""
    return sorted(f for f in (_fecha(c.get("started", "")) for c in _commits(cambio)) if f)


def _ultimo_commit(cambio: str) -> dict | None:
    """El commit más reciente del cambio, por la hora a la que empezó."""
    con_fecha = [(_fecha(c.get("started", "")), c) for c in _commits(cambio)]
    con_fecha = [(f, c) for f, c in con_fecha if f]
    return max(con_fecha, key=lambda par: par[0])[1] if con_fecha else None


@pytest.mark.parametrize("cambio", CAMBIOS)
def test_copia_antes_del_cambio(cambio):
    checkpoints = _checkpoints()
    copias = [creado for nombre, creado in checkpoints if nombre == f"antes-{cambio}"]
    assert copias, (
        f"R1 no tiene ningún checkpoint llamado antes-{cambio}: la copia se hace antes de cada cambio, con "
        f"tools system configuration generate-checkpoint name antes-{cambio}"
    )
    fechas = _fechas_de_commit(cambio)
    if not fechas:
        pytest.fail(f"{cambio} no ha llegado a R1, así que no hay copia que comparar con su commit")
    aplicado = fechas[-1]
    if min(creado for _, creado in checkpoints) > aplicado:
        # R1 guarda 10 checkpoints: tras muchas ejecuciones, la copia de entonces ya no está.
        return
    # La copia de esta ejecución: entre el commit anterior del mismo cambio (si lo hubo) y este.
    anterior = fechas[-2] if len(fechas) > 1 else None
    assert any(creado < aplicado and (anterior is None or creado > anterior) for creado in copias), (
        f"El checkpoint antes-{cambio} es posterior al commit de {cambio}: guarda la configuración ya cambiada "
        "y no sirve para volver atrás. La copia va antes del cambio"
    )


@pytest.mark.parametrize("cambio", CAMBIOS)
def test_cada_cambio_llega_a_r1(cambio):
    assert _commits(cambio), (
        f"En la historia de commits de R1 no hay ninguno con {cambio} en el comentario. "
        f'Cada cambio se aplica con commit confirmed ... comment "{cambio}"; ¿has ejecutado tu script?'
    )


def test_chg_101_se_queda():
    tiene = srl.descripcion("r1", "ethernet-1/1")
    assert tiene == DESCRIPCION, (
        f"CHG-101 debería haberse quedado: ethernet-1/1 de R1 tiene la descripción «{tiene or 'ninguna'}» "
        f"y no «{DESCRIPCION}»"
    )


def test_chg_102_se_rechaza_con_commit_confirmed():
    commit = _ultimo_commit("CHG-102")
    if commit is None:
        pytest.fail("CHG-102 no ha llegado a aplicarse en R1, así que no se ha comprobado que rompe la red")
    estado = commit.get("status", "")
    assert estado == "failed", (
        f"El último commit de CHG-102 acabó en estado «{estado}», no en failed: se quedó en R1 y después lo "
        "deshizo otra cosa (un revert al checkpoint o un cambio a mano). Aplícalo con commit confirmed y, si la "
        "comprobación posterior falla, recházalo con confirmed-reject: entonces el commit acaba en failed"
    )


def test_chg_102_vuelve_atras():
    commits = _commits("CHG-102")
    if not commits:
        pytest.fail("CHG-102 no ha llegado a aplicarse en R1, así que no se ha comprobado que rompe la red")
    next_hop = srl.get("r1", NEXT_HOP, "running")
    assert next_hop == "10.0.12.2", (
        f"El next-hop hacia la central es {next_hop}: CHG-102 sigue en R1. Tu comprobación posterior tenía "
        "que ver que pc1 ya no llega a srv1 y volver atrás"
    )


def test_pc1_llega_a_srv1():
    assert srl.hasta_que(lambda: srl.ping("r1", "192.168.20.10", origen="192.168.10.1")), (
        "Desde la LAN de la sede no se llega a srv1: la ventana de cambios tenía que dejar la sede funcionando"
    )


def _registro() -> list[str]:
    if not REGISTRO.is_file():
        pytest.fail("No encuentro registro/cambios.log: el script deja ahí, con logging, lo que hace")
    return [linea for linea in REGISTRO.read_text(encoding="utf-8").splitlines() if LINEA.match(linea)]


@pytest.mark.parametrize("cambio", CAMBIOS)
def test_registro_de_cada_cambio(cambio):
    lineas = [linea for linea in _registro() if cambio in linea]
    assert len(lineas) >= 3, (
        f"El registro tiene {len(lineas)} líneas de {cambio}, con su fecha y hora y su nivel. Apunta cada "
        "paso: la comprobación previa, la copia, el cambio, la comprobación posterior y cómo acaba"
    )


def test_registro_avisa_de_la_vuelta_atras():
    avisos = [linea for linea in _registro() if "CHG-102" in linea and re.search(r"\b(WARNING|ERROR)\b", linea)]
    assert avisos, (
        "En el registro no hay ningún WARNING ni ERROR de CHG-102. Volver atrás no es algo normal: "
        "apúntalo con log.warning (o log.error), para que destaque al leerlo"
    )
