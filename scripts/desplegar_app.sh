#!/usr/bin/env bash
# Despliegue de la App `securitymanager` (change fronted-mejorado-base, tarea 9.5).
#
# Obtiene por sí mismo todo lo que necesita (usuario del perfil, ruta del código
# en el workspace y URL de la App); no hay que sustituir nada a mano.
#
#   bash scripts/desplegar_app.sh            # andresFree (target dev del bundle)
#   bash scripts/desplegar_app.sh azure      # andresAzureDev (target azure)
#
# Pasos: compila el frontend (lint, tipos y build en frontend/dist), sube el
# bundle con `databricks bundle sync` (incluye frontend/dist, excluye fuentes),
# despliega la App existente y muestra su estado y su URL. No crea la App ni
# cambia sus scopes ni sus permisos: eso sigue siendo acción humana.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

ENTORNO="${1:-free}"
case "$ENTORNO" in
  free) TARGET="dev"; PERFIL="andresFree" ;;
  azure) TARGET="azure"; PERFIL="andresAzureDev" ;;
  *) echo "Entorno no válido: '$ENTORNO' (use 'free' o 'azure')." >&2; exit 1 ;;
esac
NOMBRE_APP="securitymanager"

LeerJson() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

USUARIO="$(databricks current-user me --profile "$PERFIL" -o json | LeerJson "d['userName']")"
RUTA_CODIGO="$(databricks bundle validate -t "$TARGET" -o json | LeerJson "d['workspace']['file_path']")"

echo "Perfil:     $PERFIL (target $TARGET)"
echo "Usuario:    $USUARIO"
echo "App:        $NOMBRE_APP"
echo "Código en:  $RUTA_CODIGO"

if ! databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json >/dev/null 2>&1; then
  echo "La App '$NOMBRE_APP' no existe en $PERFIL. Créala primero (README, sección Despliegue)." >&2
  exit 1
fi

echo "==> Compilando el frontend"
(cd frontend && npm ci --no-audit --no-fund && npm run compilar)

echo "==> Subiendo el bundle"
databricks bundle sync -t "$TARGET"

echo "==> Desplegando $NOMBRE_APP"
databricks apps deploy "$NOMBRE_APP" --source-code-path "$RUTA_CODIGO" --profile "$PERFIL"

databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json \
  | LeerJson "'Estado: ' + d.get('app_status',{}).get('state','?') + ' | Despliegue: ' + d.get('active_deployment',{}).get('status',{}).get('state','?') + '\\nURL: ' + d.get('url','')"
