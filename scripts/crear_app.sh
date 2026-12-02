#!/usr/bin/env bash
# Creación de la App `securitymanager` y permisos de su service principal
# (change fronted-mejorado-base, tarea 9.5). Lo ejecuta el HUMANO: crea un
# recurso y concede privilegios (acciones humanas según el estándar del proyecto).
#
#   bash scripts/crear_app.sh            # andresFree
#   bash scripts/crear_app.sh azure      # andresAzureDev (solo con aprobación expresa)
#
# Todo se obtiene de forma dinámica (usuario, service principal, grupo admins,
# warehouse, catálogo). Pasos:
#   1. crea la App con autorización de usuario y los scopes de C9 (si no existe);
#   2. modo broker: añade su service principal al grupo `admins` y le da los
#      entitlements databricks-sql-access, workspace-access y workspace-consume;
#   3. Unity Catalog: USE CATALOG, USE SCHEMA y SELECT/MODIFY sobre las bitácoras;
#   4. despliega con scripts/desplegar_app.sh.
# Después: abre la URL, consiente los scopes y comprueba la interfaz.
# Rollback: retirar el SP de `admins`, quitar los entitlements, REVOKE de los
# GRANT del paso 3 y `databricks apps delete securitymanager --profile <perfil>`.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

ENTORNO="${1:-free}"
case "$ENTORNO" in
  free) PERFIL="andresFree" ;;
  azure) PERFIL="andresAzureDev" ;;
  *) echo "Entorno no válido: '$ENTORNO' (use 'free' o 'azure')." >&2; exit 1 ;;
esac
NOMBRE_APP="securitymanager"
SCOPES='["sql","apps","catalog.catalogs","catalog.schemas","catalog.tables","catalog.connections","workspace.workspace"]'
ENTITLEMENTS=(databricks-sql-access workspace-access workspace-consume)

LeerJson() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

# Cuerpo JSON de la Statement Execution API. Se arma en un heredoc para no
# anidar comillas dentro de una sustitución de comandos (con llaves y comas
# anidadas, bash aplicaba la expansión de llaves y partía el diccionario).
CuerpoSentencia() {
  python3 - "$1" "$2" <<'PY'
import json, sys
print(json.dumps({"warehouse_id": sys.argv[1], "statement": sys.argv[2], "wait_timeout": "50s"}))
PY
}

# --- 1. App ------------------------------------------------------------------
if databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json >/dev/null 2>&1; then
  echo "==> La App '$NOMBRE_APP' ya existe en $PERFIL; se reutiliza."
else
  echo "==> Creando la App '$NOMBRE_APP' en $PERFIL (tarda unos minutos)"
  databricks apps create --profile "$PERFIL" --json \
    "{\"name\": \"$NOMBRE_APP\", \"description\": \"SecurityManager: control centralizado de accesos\", \"user_api_scopes\": $SCOPES}" >/dev/null
fi

APP_ID_SP="$(databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json | LeerJson "d.get('service_principal_client_id','')")"
[[ -n "$APP_ID_SP" ]] || { echo "No se obtuvo el service principal de la App." >&2; exit 1; }
ID_SCIM_SP="$(databricks service-principals list --profile "$PERFIL" --filter "applicationId eq \"$APP_ID_SP\"" -o json | LeerJson "d[0]['id']")"
echo "Service principal de la App: $APP_ID_SP (id SCIM $ID_SCIM_SP)"

# --- 2. Modo broker: grupo admins y entitlements -------------------------------
ID_ADMINS="$(databricks groups list --profile "$PERFIL" --filter 'displayName eq "admins"' -o json | LeerJson "d[0]['id']")"
echo "==> Añadiendo el service principal al grupo admins ($ID_ADMINS)"
databricks groups patch "$ID_ADMINS" --profile "$PERFIL" --json \
  "{\"schemas\": [\"urn:ietf:params:scim:api:messages:2.0:PatchOp\"], \"Operations\": [{\"op\": \"add\", \"path\": \"members\", \"value\": [{\"value\": \"$ID_SCIM_SP\"}]}]}" >/dev/null

VALORES="$(printf '{"value": "%s"},' "${ENTITLEMENTS[@]}")"
echo "==> Concediendo los entitlements: ${ENTITLEMENTS[*]}"
databricks service-principals patch "$ID_SCIM_SP" --profile "$PERFIL" --json \
  "{\"schemas\": [\"urn:ietf:params:scim:api:messages:2.0:PatchOp\"], \"Operations\": [{\"op\": \"add\", \"path\": \"entitlements\", \"value\": [${VALORES%,}]}]}" >/dev/null

# --- 3. Unity Catalog: bitácoras ----------------------------------------------
HOST="$(databricks auth env --profile "$PERFIL" 2>/dev/null | LeerJson "d['env']['DATABRICKS_HOST']")"
CATALOGO="$(DATABRICKS_HOST="$HOST" python3 -c "
import sys; sys.path.insert(0, '.')
from control_accesos.configuracion import ConfiguracionApp
print(ConfiguracionApp.Cargar().catalogo)")"
WAREHOUSE="$(databricks warehouses list --profile "$PERFIL" -o json | LeerJson "next((w['id'] for w in d if w.get('enable_serverless_compute')), d[0]['id'])")"
echo "==> Permisos de Unity Catalog sobre $CATALOGO.control_acceso_app (warehouse $WAREHOUSE)"
for SENTENCIA in \
  "GRANT USE CATALOG ON CATALOG \`$CATALOGO\` TO \`$APP_ID_SP\`" \
  "GRANT USE SCHEMA ON SCHEMA \`$CATALOGO\`.control_acceso_app TO \`$APP_ID_SP\`" \
  "GRANT SELECT, MODIFY ON TABLE \`$CATALOGO\`.control_acceso_app.bitacora_eventos TO \`$APP_ID_SP\`" \
  "GRANT SELECT, MODIFY ON TABLE \`$CATALOGO\`.control_acceso_app.bitacora_errores TO \`$APP_ID_SP\`"; do
  CUERPO="$(CuerpoSentencia "$WAREHOUSE" "$SENTENCIA")"
  ESTADO="$(databricks api post /api/2.0/sql/statements --profile "$PERFIL" --json "$CUERPO" \
    | LeerJson "d['status']['state'] + (' - ' + d['status'].get('error',{}).get('message','') if d['status']['state'] != 'SUCCEEDED' else '')")"
  echo "    $SENTENCIA -> $ESTADO"
done

# --- 4. Despliegue -------------------------------------------------------------
bash scripts/desplegar_app.sh "$ENTORNO"
echo
echo "Abre la URL, consiente los scopes que pida Databricks y comprueba el menú principal."
