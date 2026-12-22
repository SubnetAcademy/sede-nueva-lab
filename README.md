# La sede nueva: laboratorio local

Los laboratorios en tu equipo del curso **Automatización de redes con Python, Ansible y APIs**
de [Subnet Academy](https://subnetacademy.com). Las lecciones, las pistas y las soluciones están
en el curso; aquí está lo que necesitas en tu equipo: la red de la sede, las versiones exactas
de las herramientas y los comprobadores.

No clones este repositorio: crea el tuyo a partir de él (lección 4.4).

```bash
gh repo create sede-nueva-lab --template SubnetAcademy/sede-nueva-lab --private --clone
```

## La red

```
  pc1 ──────── R1 ──────────── R2 ──────── srv1
 .10   e1-2   .1  e1-1   e1-1  .2  e1-2   .10
192.168.10.0/24     10.0.12.0/30     192.168.20.0/24
```

R1 y R2 son Nokia SR Linux 26.7.2; pc1 y srv1, contenedores Alpine. Gestión en
172.20.30.0/24: R1 es la .11 y R2 la .12. Usuario `admin`, contraseña `NokiaSrl1!`.

## Cada día

```bash
uv sync                                   # instalar o poner al día Python y las herramientas
containerlab deploy -t sede.clab.yml      # levantar la sede
containerlab destroy -t sede.clab.yml     # apagarla (lo guardado con save startup se conserva)
containerlab deploy -t sede.clab.yml --reconfigure   # empezar de cero, sin configuración
```

Entrar en un equipo:

```bash
ssh admin@clab-sede-r1                    # la CLI de SR Linux
docker exec -it clab-sede-pc1 sh          # el terminal de pc1
```

## Comprobadores

Cada laboratorio tiene el suyo. Solo leen la red: nunca cambian nada.

```bash
uv run pytest comprobar/test_entorno.py   # tu entorno, listo (lección 4.4)
uv run pytest comprobar/test_lab4.py      # Lab 4 · Primera topología
uv run pytest comprobar/test_lab4b.py     # Lab 4B · Del simulador al equipo real
uv run pytest comprobar/test_lab4c.py     # Lab 4C · Un cambio con vuelta atrás
uv run pytest comprobar/test_hilos.py     # Lección 4.7 · Muchos equipos a la vez
uv run pytest comprobar/test_lab5a.py     # Lab 5A · OSPF en la sede, con Ansible
uv run pytest comprobar/test_lab5b.py     # Lab 5B · Deriva de configuración
uv run pytest comprobar/test_lab5c.py     # Lab 5C · A roles
uv run pytest comprobar/test_lab5d.py     # Lab 5D · Una ventana por tandas
uv run pytest comprobar/test_lab6a.py     # Lab 6A · La sede en NetBox
uv run pytest comprobar/test_lab6b.py     # Lab 6B · Desplegar desde NetBox
uv run pytest comprobar/test_lab7a.py     # Lab 7A · Errores en los datos
uv run pytest comprobar/test_lab7b.py     # Lab 7B · El pipeline (mira GitHub con gh)
uv run pytest comprobar/test_lab7c.py     # Lab 7C · Una propuesta de un asistente
uv run pytest comprobar/test_proyecto.py  # Proyecto final · La sede nueva abre
```

`herramientas/` tiene lo que prepara la situación de algún laboratorio (por ejemplo,
`deriva_lab5b.py` hace cambios a mano en la sede para el Lab 5B, y `errores_lab7a.py` mete
errores en NetBox para el 7A).

pyATS (lección 7.5) no se instala con el resto: `uv sync --group pyats`.

Cuando todo sale `passed`, marca el laboratorio como completado en el curso.

## NetBox (Módulo 6)

NetBox 4.7.5 con netbox-docker 5.1.2, fuera de este repositorio (lección 6.2):

```bash
cd ~
git clone -b 5.1.2 --depth 1 https://github.com/netbox-community/netbox-docker.git
cd netbox-docker
cp ~/sede-nueva-lab/netbox/docker-compose.override.yml .
docker compose up -d --wait               # la primera vez, entre 5 y 12 minutos
export NETBOX_TOKEN=nbt_sedelab00001.0123456789abcdef0123456789abcdef01234567
```

Web en http://localhost:8000 (usuario `admin`, contraseña `Sede-NetBox-2026`). Credenciales de
laboratorio: no las uses en un NetBox de verdad. Gasta unos 1,35 GB de RAM.

## Requisitos

8 GB de RAM como mínimo (16 GB recomendados): cada router gasta unos 1,7 GB. Linux, Windows con
WSL2 o Mac con una máquina Linux (OrbStack). El Módulo 4 del curso lo instala todo paso a paso.
