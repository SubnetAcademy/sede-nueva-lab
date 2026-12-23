"""Lo que necesitan los comprobadores para preguntar a los routers de la sede.

Hablan con R1 y R2 por JSON-RPC, la API HTTP de SR Linux, con `requests`: lo
mismo que viste en el Módulo 3, contra un equipo de verdad. Solo leen: un
comprobador nunca cambia la red.
"""

import os
import re
import time
from pathlib import Path

import requests
import urllib3

# Los routers usan el certificado autofirmado que les genera Containerlab.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

RAIZ = Path(__file__).resolve().parent.parent
LAB_DIR = RAIZ / "clab-sede"

ROUTERS = {"r1": "172.20.30.11", "r2": "172.20.30.12"}

# Las credenciales por defecto de SR Linux en Containerlab. Si las cambias,
# díselas al comprobador con estas dos variables de entorno.
USUARIO = os.environ.get("SEDE_USUARIO", "admin")
CLAVE = os.environ.get("SEDE_CLAVE", "NokiaSrl1!")


def hasta_que(condicion, segundos: float = 12, cada: float = 2):
    """Repite `condicion()` hasta que dé un valor verdadero o pase el tiempo.

    Justo después de un commit, la red tarda unos segundos en asentarse (las
    rutas se instalan, OSPF converge): un comprobador no debe fallar por
    llegar demasiado pronto. Devuelve el último valor obtenido.
    """
    limite = time.monotonic() + segundos
    while True:
        valor = condicion()
        if valor or time.monotonic() >= limite:
            return valor
        time.sleep(cada)


class ErrorDelRouter(Exception):
    """El router respondió, pero con un error de JSON-RPC."""


def _rpc(router: str, method: str, commands: list, timeout: float = 30) -> list:
    respuesta = requests.post(
        f"https://{ROUTERS[router]}/jsonrpc",
        auth=(USUARIO, CLAVE),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": {"commands": commands}},
        verify=False,
        timeout=timeout,
    )
    respuesta.raise_for_status()
    datos = respuesta.json()
    if "error" in datos:
        raise ErrorDelRouter(f"{router}: {datos['error'].get('message')}")
    return datos["result"]


def get(router: str, path: str, datastore: str = "state"):
    """Lee una rama del árbol YANG de SR Linux. Devuelve None si no existe."""
    try:
        datos = _rpc(router, "get", [{"path": path, "datastore": datastore}])[0]
        # SR Linux devuelve {} para un camino que no tiene nada configurado.
        return None if datos == {} else datos
    except ErrorDelRouter as e:
        if "not found" in str(e).lower() or "no data" in str(e).lower():
            return None
        raise


def cli(router: str, comando: str) -> str:
    """Ejecuta un comando de la CLI (un show, un ping) y devuelve su texto."""
    return _rpc(router, "cli", [comando], timeout=60)[0].get("text", "")


def responde(router: str) -> bool:
    """¿Contesta el router por JSON-RPC con las credenciales del curso?"""
    try:
        _rpc(router, "get", [{"path": "/system/information/version", "datastore": "state"}], timeout=5)
        return True
    except Exception:
        return False


def ping(router: str, destino: str, origen: str | None = None, veces: int = 3) -> bool:
    """Ping desde un router, en la network-instance default. True si vuelve alguna respuesta."""
    comando = f"ping {destino} network-instance default -c {veces} -W 1"
    if origen:
        comando += f" -I {origen}"
    try:
        texto = cli(router, comando)
    except ErrorDelRouter:
        # Por ejemplo, si aún no existe la network-instance default.
        return False
    recibidos = re.search(r"(\d+) received", texto)
    return bool(recibidos and int(recibidos.group(1)) > 0)


def ipv4_de(router: str, subinterfaz: str) -> list[str]:
    """Las direcciones IPv4 configuradas en una subinterfaz ('ethernet-1/1.0')."""
    nombre, indice = subinterfaz.rsplit(".", 1)
    datos = get(router, f"/interface[name={nombre}]/subinterface[index={indice}]/ipv4/address", "running")
    return [a["ip-prefix"] for a in (datos or {}).get("address", [])]


def interfaces_de(router: str, instancia: str = "default") -> list[str]:
    """Las subinterfaces que pertenecen a una network-instance."""
    datos = get(router, f"/network-instance[name={instancia}]/interface", "running")
    return [i["name"] for i in (datos or {}).get("interface", [])]


def rutas(router: str) -> dict[str, str]:
    """La tabla de rutas IPv4 de la instancia default: {prefijo: tipo}."""
    datos = get(router, "/network-instance[name=default]/route-table/ipv4-unicast/route")
    return {
        r["ipv4-prefix"]: r["route-type"].split(":")[-1]
        for r in (datos or {}).get("route", [])
        if r.get("active")
    }


def startup(router: str) -> str:
    """El texto de la configuración guardada (la que carga el router al arrancar)."""
    fichero = LAB_DIR / router / "config" / "config.json"
    try:
        return fichero.read_text()
    except OSError:
        return ""


def sin_guardar(router: str, textos: list[str]) -> list[str]:
    """De una lista de textos (direcciones, nombres), los que faltan en la configuración guardada."""
    guardada = startup(router)
    return [t for t in textos if t not in guardada]


def vecinos_ospf(router: str, subinterfaz: str = "ethernet-1/1.0") -> dict[str, str]:
    """Los vecinos OSPF de una subinterfaz: {router-id: estado}, con el estado sin prefijo ('full')."""
    datos = get(
        router,
        "/network-instance[name=default]/protocols/ospf/instance[name=main]"
        f"/area[area-id=0.0.0.0]/interface[interface-name={subinterfaz}]/neighbor",
    )
    return {v["router-id"]: v["adjacency-state"].split(":")[-1] for v in (datos or {}).get("neighbor", [])}


def descripcion(router: str, interfaz: str) -> str | None:
    datos = get(router, f"/interface[name={interfaz}]/description", "running")
    return datos if isinstance(datos, str) else None


def ospf_configurado(router: str) -> bool:
    """¿Existe la instancia OSPF 'main' en la configuración? (Para no esperar en balde.)"""
    try:
        return get(router, "/network-instance[name=default]/protocols/ospf/instance[name=main]", "running") is not None
    except ErrorDelRouter:
        return False


def set_(router: str, cambios: list[dict]) -> None:
    """Aplica cambios en un solo commit. Solo lo usan las herramientas de los
    laboratorios que preparan una situación (nunca un comprobador)."""
    _rpc(router, "set", cambios)
