#!/usr/bin/env bash
# =============================================================================
# Despliegue del spike de arquitectura (change fronted-mejorado-base, tarea 2.3)
# =============================================================================
# Acción humana: la ejecuta el humano con su propio perfil del CLI. Todos los
# valores se obtienen de forma dinámica (usuario, warehouse, nombre de la App,
# service principal y URL); no hay que sustituir nada a mano.
#
# Uso, desde la raíz del repositorio o desde esta carpeta:
#
#   bash spikes/arquitectura/desplegar_spike.sh                 # andresFree
#   bash spikes/arquitectura/desplegar_spike.sh azure           # andresAzureDev
#
# Variante de compilación en la plataforma (dato comparativo de la tarea 2.4):
# despliega el spike SIN `dist/` y con un `package.json`, para observar si
# Databricks Apps compila el frontend por sí misma. Reemplaza el despliegue
# actual de la App de spike; después se vuelve a ejecutar el modo normal:
#
#   bash spikes/arquitectura/desplegar_spike.sh free compilacion
#
# Sonda informativa del scope `access-management` (tarea 2.6): añade ese scope
# a la App conservando el resto de su definición (`apps update` sustituye la
# App completa) y muestra la respuesta literal de la plataforma:
#
#   bash spikes/arquitectura/desplegar_spike.sh free scope
#
# Opcional, para la sonda del logo por Volumes (tarea 2.5): exportar antes la
# ruta de una imagen ya subida a un volumen. El script concede al service
# principal de la App los permisos mínimos para leerla:
#
#   export SPIKE_RUTA_LOGO_VOLUMEN="/Volumes/<catalogo>/<esquema>/<volumen>/logo.svg"
#   export SPIKE_RUTA_LOGO_ABFSS="abfss://<contenedor>@<cuenta>.dfs.core.windows.net/logo.svg"
#
# Nunca escribe tokens ni secretos en archivos ni en la salida.
# =============================================================================
set -euo pipefail

# --- Entorno -----------------------------------------------------------------
ENTORNO="${1:-free}"
MODO="${2:-normal}"
if [[ "$MODO" != "normal" && "$MODO" != "compilacion" && "$MODO" != "scope" ]]; then
  echo "Modo no válido: '$MODO' (use 'normal', 'compilacion' o 'scope')." >&2; exit 1
fi
case "$ENTORNO" in
  free)  PERFIL="andresFree";     TARGET="dev" ;;
  azure) PERFIL="andresAzureDev"; TARGET="azure" ;;
  *) echo "Entorno no válido: '$ENTORNO' (use 'free' o 'azure')." >&2; exit 1 ;;
esac

DIRECTORIO_SPIKE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIRECTORIO_FRONTEND="$(cd "$DIRECTORIO_SPIKE/../../frontend" && pwd)"
cd "$DIRECTORIO_SPIKE"

# Lee un valor de un JSON recibido por la entrada estándar.
LeerJson() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

# --- 1. Valores dinámicos ----------------------------------------------------
NOMBRE_APP="$(LeerJson "d['nombre_app_spike']" < configuracion_spike.json)"
USUARIO="$(databricks current-user me --profile "$PERFIL" -o json | LeerJson "d['userName']")"
RUTA_CODIGO="/Workspace/Users/${USUARIO}/${NOMBRE_APP}"
# Warehouse autorizado por el humano para el workspace (SPIKE_ID_WAREHOUSE); si no
# se indica, el primero serverless.
ID_WAREHOUSE="${SPIKE_ID_WAREHOUSE:-$(databricks warehouses list --profile "$PERFIL" -o json \
  | LeerJson "next((w['id'] for w in d if w.get('enable_serverless_compute')), d[0]['id'] if d else '')")}"
if [[ -z "$ID_WAREHOUSE" ]]; then
  echo "No hay ningún SQL warehouse en el perfil $PERFIL." >&2; exit 1
fi

echo "Perfil:      $PERFIL (target $TARGET)"
echo "Usuario:     $USUARIO"
echo "App:         $NOMBRE_APP"
echo "Warehouse:   $ID_WAREHOUSE"
echo "Código en:   $RUTA_CODIGO"

# --- Sonda del scope access-management (tarea 2.6) ---------------------------
if [[ "$MODO" == "scope" ]]; then
  SCOPE_PRUEBA="access-management"
  CUERPO="$(databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json | python3 -c "
import json, sys
app = json.load(sys.stdin)
scopes = list(dict.fromkeys((app.get('user_api_scopes') or []) + ['$SCOPE_PRUEBA']))
print(json.dumps({'name': app['name'], 'description': app.get('description', ''),
                  'resources': app.get('resources', []), 'user_api_scopes': scopes}))")"
  echo "==> Solicitando el scope $SCOPE_PRUEBA para $NOMBRE_APP"
  set +e
  RESPUESTA="$(databricks apps update "$NOMBRE_APP" --profile "$PERFIL" --json "$CUERPO" -o json 2>&1)"
  CODIGO=$?
  set -e
  echo "Código de salida: $CODIGO"
  echo "$RESPUESTA" | python3 -c "
import json, sys
texto = sys.stdin.read()
try:
    app = json.loads(texto)
    print('Aceptado. Scopes declarados:', app.get('user_api_scopes'))
    print('Scopes efectivos:', app.get('effective_user_api_scopes'))
except json.JSONDecodeError:
    print('Respuesta literal de la plataforma:'); print(texto.strip())"
  echo
  echo "Si fue aceptado, abre la App, vuelve a consentir y descarga de nuevo la"
  echo "evidencia (la fila permisos_warehouse_llamante se repite con el scope)."
  exit 0
fi

# --- Variante: compilación en la plataforma (tarea 2.4) ----------------------
if [[ "$MODO" == "compilacion" ]]; then
  RUTA_CODIGO_VARIANTE="${RUTA_CODIGO}-compilacion"
  ESCENARIO="$(mktemp -d)"
  trap 'rm -rf "$ESCENARIO"' EXIT
  echo "==> Preparando la variante sin dist/ en $ESCENARIO"
  cp app.py app.yaml requirements.txt configuracion_spike.json "$ESCENARIO/"
  cp web/index.html "$ESCENARIO/index.html"
  cp -R web/src "$ESCENARIO/src"
  VERSION_VITE="$(python3 -c "import json;print(json.load(open('$DIRECTORIO_FRONTEND/package.json'))['devDependencies']['vite'])")"
  VERSION_TS="$(python3 -c "import json;print(json.load(open('$DIRECTORIO_FRONTEND/package.json'))['devDependencies']['typescript'])")"
  python3 - "$ESCENARIO" "$VERSION_VITE" "$VERSION_TS" "$PERFIL" "$RUTA_CODIGO_VARIANTE" <<'PY'
import json, sys
escenario, vite, typescript, perfil, ruta = sys.argv[1:6]
json.dump({
    "name": "securitymanager-spike-api-compilacion",
    "private": True,
    "type": "module",
    "scripts": {"build": "vite build --base ./ --outDir dist --emptyOutDir"},
    "devDependencies": {"vite": vite, "typescript": typescript},
}, open(f"{escenario}/package.json", "w"), indent=2)
open(f"{escenario}/databricks.yml", "w").write(
    "bundle:\n  name: securitymanager-spike-api-compilacion\n"
    "sync:\n  exclude:\n    - databricks.yml\n"
    f"targets:\n  variante:\n    default: true\n    workspace:\n      profile: {perfil}\n"
    f"      file_path: {ruta}\n"
)
PY
  echo "==> Subiendo la variante (sin dist/)"
  (cd "$ESCENARIO" && databricks bundle sync -t variante)
  echo "==> Desplegando la variante"
  databricks apps deploy "$NOMBRE_APP" --source-code-path "$RUTA_CODIGO_VARIANTE" --profile "$PERFIL" || true
  databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json \
    | LeerJson "'Despliegue: ' + d.get('active_deployment',{}).get('status',{}).get('state','?') + ' - ' + d.get('active_deployment',{}).get('status',{}).get('message','') + ' | App: ' + d.get('app_status',{}).get('state','?')"
  URL_APP="$(databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json | LeerJson "d.get('url','')")"
  echo
  echo "Abre la App. Si la fila 'estaticos' sale 'ok', la plataforma compiló el"
  echo "frontend; si la página no carga, no lo compiló. Copia el resultado y los"
  echo "registros del despliegue (pestaña Logs de la App) y luego vuelve al modo"
  echo "normal con: bash spikes/arquitectura/desplegar_spike.sh $ENTORNO"
  echo
  echo "URL: $URL_APP"
  exit 0
fi

# --- 2. Compilar el frontend del spike --------------------------------------
# Las sondas del change spikes-extension-capacidades (retención y ABAC OBO) son
# solo API: si el frontend no tiene sus dependencias instaladas, se despliega
# sin `dist/` en lugar de instalar nada (la salud y el API responden igual).
if [[ -d "$DIRECTORIO_FRONTEND/node_modules" ]]; then
  echo "==> Compilando el frontend del spike"
  (cd "$DIRECTORIO_FRONTEND" && npx vite build ../spikes/arquitectura/web --base ./ --outDir ../dist --emptyOutDir)
else
  echo "==> Sin frontend/node_modules: se despliega solo el API del spike (sin dist/)"
fi

# --- 3. Crear la App si no existe --------------------------------------------
if databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json >/dev/null 2>&1; then
  echo "==> La App $NOMBRE_APP ya existe; se reutiliza"
else
  echo "==> Creando la App $NOMBRE_APP"
  databricks apps create --profile "$PERFIL" --json "$(python3 - "$NOMBRE_APP" "$ID_WAREHOUSE" <<'PY'
import json, sys
nombre, id_warehouse = sys.argv[1:3]
scopes = json.load(open("configuracion_spike.json", encoding="utf-8"))["user_api_scopes"]
print(json.dumps({
    "name": nombre,
    "description": "Spike de arquitectura (fronted-mejorado-base; reutilizada por spikes-extension-capacidades)",
    "user_api_scopes": scopes,
    "resources": [{"name": "sql-warehouse",
                   "sql_warehouse": {"id": id_warehouse, "permission": "CAN_USE"}}],
}))
PY
)"
fi

# Scopes de la configuración (change spikes-extension-capacidades, D7): las
# sondas OBO de ABAC se ejecutan con los mismos scopes que la App real. Si la
# App ya existía con otros, se actualizan conservando el resto de su
# definición (`apps update` sustituye la App completa).
CUERPO_SCOPES="$(databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json | python3 -c "
import json, sys
app = json.load(sys.stdin)
deseados = json.load(open('configuracion_spike.json', encoding='utf-8'))['user_api_scopes']
if sorted(app.get('user_api_scopes') or []) == sorted(deseados):
    print('')
else:
    print(json.dumps({'name': app['name'], 'description': app.get('description', ''),
                      'resources': app.get('resources', []), 'user_api_scopes': deseados}))")"
if [[ -n "$CUERPO_SCOPES" ]]; then
  echo "==> Actualizando los scopes de la App a los de la configuración"
  databricks apps update "$NOMBRE_APP" --profile "$PERFIL" --json "$CUERPO_SCOPES" -o json >/dev/null
fi
CLIENTE_SP="$(databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json | LeerJson "d.get('service_principal_client_id','')")"
echo "SP de la App: $CLIENTE_SP"

# --- 4. Rutas del logo (opcionales) y permisos mínimos del SP ----------------
RUTA_LOGO_VOLUMEN="${SPIKE_RUTA_LOGO_VOLUMEN:-}"
RUTA_LOGO_ABFSS="${SPIKE_RUTA_LOGO_ABFSS:-}"

EjecutarSql() {
  databricks api post /api/2.0/sql/statements --profile "$PERFIL" --json "$(python3 - "$ID_WAREHOUSE" "$1" <<'PY'
import json, sys
print(json.dumps({"warehouse_id": sys.argv[1], "statement": sys.argv[2], "wait_timeout": "50s"}))
PY
)" | LeerJson "d['status']['state'] + (' - ' + d['status']['error']['message'] if d['status'].get('error') else '')"
}

if [[ -n "$RUTA_LOGO_VOLUMEN" ]]; then
  IFS='/' read -r _ _ CATALOGO ESQUEMA VOLUMEN _ <<< "$RUTA_LOGO_VOLUMEN"
  echo "==> Concediendo lectura del volumen $CATALOGO.$ESQUEMA.$VOLUMEN al SP de la App"
  EjecutarSql "GRANT USE CATALOG ON CATALOG \`$CATALOGO\` TO \`$CLIENTE_SP\`"
  EjecutarSql "GRANT USE SCHEMA ON SCHEMA \`$CATALOGO\`.\`$ESQUEMA\` TO \`$CLIENTE_SP\`"
  EjecutarSql "GRANT READ VOLUME ON VOLUME \`$CATALOGO\`.\`$ESQUEMA\`.\`$VOLUMEN\` TO \`$CLIENTE_SP\`"
fi

# app.yaml lleva las rutas vacías en el repositorio: se rellenan solo durante
# la subida y se restauran al terminar, pase lo que pase.
cp app.yaml app.yaml.original
trap 'mv -f "$DIRECTORIO_SPIKE/app.yaml.original" "$DIRECTORIO_SPIKE/app.yaml"' EXIT
python3 - "$RUTA_LOGO_VOLUMEN" "$RUTA_LOGO_ABFSS" <<'PY'
import sys
volumen, abfss = sys.argv[1:3]
texto = open("app.yaml", encoding="utf-8").read()
texto = texto.replace('- name: "SPIKE_RUTA_LOGO_VOLUMEN"\n    value: ""', f'- name: "SPIKE_RUTA_LOGO_VOLUMEN"\n    value: "{volumen}"')
texto = texto.replace('- name: "SPIKE_RUTA_LOGO_ABFSS"\n    value: ""', f'- name: "SPIKE_RUTA_LOGO_ABFSS"\n    value: "{abfss}"')
open("app.yaml", "w", encoding="utf-8").write(texto)
PY

# --- 5. Subir y desplegar ------------------------------------------------------
echo "==> Subiendo el código (incluye dist/)"
databricks bundle sync -t "$TARGET"
echo "==> Desplegando"
databricks apps deploy "$NOMBRE_APP" --source-code-path "$RUTA_CODIGO" --profile "$PERFIL"

URL_APP="$(databricks apps get "$NOMBRE_APP" --profile "$PERFIL" -o json | LeerJson "d.get('url','')")"
echo
echo "Listo. Abre la App, consiente, espera a que terminen las sondas y pulsa"
echo "«Descargar evidencia». Guarda el archivo en:"
echo "  results/fronted-mejorado-base/spike_arquitectura.json"
echo
echo "URL: $URL_APP"
