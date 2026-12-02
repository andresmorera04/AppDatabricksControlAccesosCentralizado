/**
 * Catálogo único de textos visibles de la interfaz, en español (change
 * fronted-mejorado-base, design.md D9; spec `ui-navigation` «Navegación y
 * textos en español»).
 *
 * Ningún componente escribe textos visibles literales: los toma de aquí o de
 * la configuración (nombre y descripción de la aplicación). Una prueba
 * estática lo verifica (`sinTextosLiterales.test.ts`).
 */
export const TEXTOS = {
  aplicacion: {
    cargando: "Cargando…",
    nombrePorDefecto: "SecurityManager",
  },
  funciones: {
    otorgar: {
      nombre: "Otorgar accesos",
      descripcion:
        "Concede privilegios a usuarios, grupos o service principals sobre objetos de Databricks, revisando el resultado antes de aplicarlo.",
    },
  },
  menuPrincipal: {
    tituloFunciones: "¿Qué quieres hacer?",
    accionEntrar: "Entrar",
  },
  navegacion: {
    inicio: "Inicio",
    abrirMenu: "Abrir el menú de navegación",
    cerrarMenu: "Cerrar el menú de navegación",
    tituloMenu: "Navegación",
    descripcionMenu: "Elige a qué pantalla quieres ir.",
  },
  identidad: {
    conectadoComo: "Conectado como",
    verificando: "Verificando tu identidad…",
    sinIdentidadTitulo: "No pudimos verificar tu identidad",
    sinIdentidadMensaje:
      "Abre la aplicación desde Databricks para que tu sesión se envíe con cada petición. Mientras tanto, las funciones no están disponibles.",
    reintentar: "Reintentar",
  },
  descarte: {
    titulo: "¿Descartar la selección en curso?",
    mensaje:
      "Tienes una selección o una previsualización sin confirmar. Si sales de esta pantalla, se perderá.",
    confirmar: "Descartar y salir",
    cancelar: "Seguir aquí",
  },
  seleccion: {
    buscar: "Buscar",
    listando: "Listando…",
    elegirUna: "Elige una opción",
    ningunoElegido: "Ninguno elegido",
    elegidos: "Elegidos",
    quitar: "Quitar",
    actualizar: "Actualizar",
    sinCoincidencias: "Ninguna opción coincide con la búsqueda.",
    cantidadElegida: (cantidad: number) => (cantidad === 1 ? "1 elegido" : `${cantidad} elegidos`),
  },
  otorgar: {
    introduccion:
      "Elige a quién, sobre qué objetos y con qué privilegios. Antes de aplicar nada verás qué ítems pueden ejecutarse y por qué.",
    pasoPrincipales: "1. ¿A quién?",
    pasoObjetos: "2. ¿Sobre qué?",
    pasoPrivilegios: "3. ¿Con qué privilegios?",
    pasoRevision: "4. Revisa y confirma",
    tipoPrincipal: "Tipo de principal",
    principales: "Principals",
    tipoObjeto: "Tipo de objeto",
    catalogo: "Catálogo",
    esquema: "Esquema",
    objetos: "Objetos",
    privilegios: "Privilegios",
    sinPrincipales: "No hay principals de este tipo en el workspace.",
    sinCatalogos: "No hay catálogos visibles para ti.",
    sinEsquemas: "Este catálogo no tiene esquemas visibles.",
    sinObjetos: "No hay objetos de este tipo en el contenedor elegido.",
    sinPrivilegios: "Este tipo de objeto no tiene privilegios que otorgar.",
    eligeTipoPrincipal: "Elige primero el tipo de principal.",
    eligeTipoObjeto: "Elige primero el tipo de objeto.",
    previsualizar: "Previsualizar",
    previsualizando: "Previsualizando…",
    limpiar: "Limpiar selección",
    errorCatalogos: "No se pudieron cargar los tipos y privilegios.",
  },
  revision: {
    titulo: "4. Revisa y confirma",
    tablaPrevisualizacion: "Previsualización de los ítems",
    tablaReporte: "Resultado de cada ítem",
    resumenPrevisualizacion: (ejecutables: number, bloqueados: number) =>
      `${ejecutables} ${ejecutables === 1 ? "ítem se puede ejecutar" : "ítems se pueden ejecutar"} · ${bloqueados} ${bloqueados === 1 ? "bloqueado" : "bloqueados"}`,
    ningunoEjecutable: "Ningún ítem puede ejecutarse. Revisa los motivos de cada bloqueo y ajusta la selección.",
    explicacionConfirmar: "Al confirmar se otorgarán solo los ítems ejecutables; los bloqueados no se intentan.",
    confirmar: "Confirmar y otorgar",
    confirmando: "Otorgando…",
    tituloResultado: "Resultado",
    totales: "Totales por estado",
    totalItems: (cantidad: number) => `Total de ítems: ${cantidad}`,
    nuevaSolicitud: "Nueva solicitud",
    columnaPrincipal: "Principal",
    columnaPrivilegio: "Privilegio",
    columnaObjeto: "Objeto",
    columnaEstado: "Estado",
    columnaDetalle: "Detalle",
    estados: {
      ejecutable: "Ejecutable",
      otorgado: "Otorgado",
      fallido: "Fallido",
      privilegios_insuficientes: "Privilegios insuficientes",
    },
  },
  tiposPrincipal: {
    usuario: "Usuario",
    grupo: "Grupo",
    service_principal: "Service principal",
  },
  tiposObjeto: {
    catalogo: "Catálogo",
    esquema: "Esquema",
    tabla_delta: "Tabla delta",
    streaming_table: "Streaming table",
    vista_materializada: "Vista materializada",
    vista_sql: "Vista SQL",
    volumen: "Volumen",
    modelo_ml: "Modelo de ML",
    external_location: "External location",
    connection: "Connection",
    computo_clasico: "Cómputo clásico",
    computo_serverless: "Cómputo serverless",
    sql_warehouse: "SQL warehouse",
    databricks_app: "Databricks App",
    uso_token: "Uso de tokens",
  },
  pantallaNoEncontrada: {
    titulo: "Esta pantalla no existe",
    accion: "Volver al inicio",
  },
} as const;

export type ClaveFuncion = keyof typeof TEXTOS.funciones;
