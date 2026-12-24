#!/usr/bin/env bash
# Monta un Moodle de pruebas en localhost con el paquete SCORM y las preguntas de un curso.
#
#   bash pruebas/moodle/montar.sh <carpeta de trabajo> <curso_scorm12.zip> <preguntas_moodle.xml>
#
# La carpeta de trabajo va fuera del repositorio: ahí quedan Moodle y las contraseñas.
set -euo pipefail

VERSION=5.3.2
RAMA=stable503
SHA256=69ba3599264548129277efa3cc1a728c866d05e6ed67d810b4c04f2986b6d9ce
# El commit de moodle-docker con el que hice la prueba
MOODLE_DOCKER=f0583ec8b00ebdefef51c99f15cd37e19299a998

if [ $# -ne 3 ]; then
  sed -n '2,6p' "$0"
  exit 1
fi
aqui="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$aqui/../.." && pwd)"
paquete="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
preguntas="$(cd "$(dirname "$3")" && pwd)/$(basename "$3")"
mkdir -p "$1"
trabajo="$(cd "$1" && pwd)"
case "$trabajo/" in
  "$repo"/*) echo "La carpeta de trabajo tiene que estar fuera del repositorio"; exit 1 ;;
esac
cd "$trabajo"

if [ ! -d moodle-docker ]; then
  git clone -q -c core.autocrlf=false https://github.com/moodlehq/moodle-docker.git
  git -C moodle-docker checkout -q "$MOODLE_DOCKER"
fi
mkdir -p descarga moodle
tgz="descarga/moodle-$VERSION.tgz"
[ -f "$tgz" ] || curl -fL -o "$tgz" "https://packaging.moodle.org/$RAMA/moodle-$VERSION.tgz"
echo "$SHA256  $tgz" | sha256sum -c -

# Contraseñas al azar, solo en la carpeta de trabajo
if [ ! -f claves.env ]; then
  (umask 077; {
    echo "CLAVE_ADMIN=$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')"
    echo "CLAVE_ALUMNO=$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')"
  } > claves.env)
fi
. ./claves.env

# El código de Moodle va en un volumen: montado desde Windows son 50.000 archivos y va lento
cat > moodle-docker/local.yml <<'YML'
services:
  webserver:
    volumes:
      - codigo:/var/www/html
volumes:
  codigo:
YML

export COMPOSE_PROJECT_NAME=moodle-minicursos
export MOODLE_DOCKER_WWWROOT="$trabajo/moodle"
export MOODLE_DOCKER_DB=pgsql
export MOODLE_DOCKER_DB_VERSION=17
export MOODLE_DOCKER_PHP_VERSION=8.3
export MOODLE_DOCKER_WEB_PORT="127.0.0.1:${PUERTO:-8000}"
# Git Bash convierte a rutas de Windows las que empiezan por /; las del contenedor, no
export MSYS2_ARG_CONV_EXCL='/var;/tmp'
if command -v cygpath > /dev/null; then
  MOODLE_DOCKER_WWWROOT="$(cygpath -m "$MOODLE_DOCKER_WWWROOT")"
fi
mdc() { bash moodle-docker/bin/moodle-docker-compose "$@"; }

# Sin selenium ni exttests, que son para los tests del propio Moodle
mdc up -d webserver
until mdc exec -T db pg_isready -q -U moodle; do sleep 1; done

if ! mdc exec -T webserver test -f /var/www/html/config.php; then
  echo "Copiando el código de Moodle"
  mdc exec -T webserver tar -xzf - --strip-components=1 -C /var/www/html < "$tgz"
  mdc exec -T webserver sh -c 'cat > /var/www/html/config.php' < moodle-docker/config.docker-template.php
  # La imagen elige la raíz web al arrancar, y entonces todavía no estaba el código
  mdc restart webserver
fi
if ! mdc exec -T webserver php admin/cli/cfg.php --name=version > /dev/null 2>&1; then
  mdc exec -T webserver php admin/cli/install_database.php --agree-license \
    --fullname="Pruebas de minicursos" --shortname=pruebas \
    --adminpass="$CLAVE_ADMIN" --adminemail=admin@example.com > instalacion.log
fi

mdc exec -T webserver mkdir -p /tmp/prueba
mdc exec -T webserver sh -c 'cat > /tmp/prueba/curso.zip' < "$paquete"
mdc exec -T webserver sh -c 'cat > /tmp/prueba/preguntas.xml' < "$preguntas"
mdc exec -T webserver sh -c 'cat > /tmp/prueba/preparar.php' < "$aqui/preparar.php"
mdc exec -T webserver sh -c 'cat > /tmp/prueba/resultado.php' < "$aqui/resultado.php"
mdc exec -T -u www-data -e CLAVE_ALUMNO="$CLAVE_ALUMNO" webserver php /tmp/prueba/preparar.php

echo
echo "Moodle $VERSION en http://localhost:${PUERTO:-8000}, usuarios admin y alumno."
echo "Las contraseñas están en claves.env, dentro de la carpeta de trabajo."
