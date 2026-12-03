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
  selector: {
    escribirOPegar: (etiqueta: string) => `Escribir o pegar nombres: ${etiqueta}`,
    ayudaEntrada: "Escribe un nombre y pulsa Intro, o pega varios separados por coma, punto y coma, barra vertical, salto de línea o tabulación.",
    marcarVisibles: "Marcar visibles",
    limpiar: "Limpiar",
    buscandoEnWorkspace: "Buscando en el workspace…",
    listadoTruncado: "Se muestran solo las primeras opciones; escribe en el buscador para buscar en el workspace.",
    masResultados: "Hay más resultados de los mostrados; afina la búsqueda.",
    errorBusqueda: "No se pudo buscar en el workspace. Vuelve a intentarlo.",
    estados: {
      validando: "Validando",
      valida: "Válido",
      error: "Con error",
      ambigua: "Ambiguo: elige uno",
      no_verificable: "No se pudo validar",
    },
    recuentoValidos: (cantidad: number) => (cantidad === 1 ? "1 válido" : `${cantidad} válidos`),
    recuentoConError: (cantidad: number) => `${cantidad} con error`,
    quitarInvalidos: "Quitar inválidos",
    editarNombre: (texto: string) => `Corregir ${texto}`,
    reintentar: "Reintentar",
    reintentarNombre: (texto: string) => `Reintentar la validación de ${texto}`,
    elegirCandidato: (etiqueta: string) => `Elegir ${etiqueta}`,
    soloUno: "Este campo admite un solo elemento; escribe o pega un único nombre.",
    excedeMaximo: (maximo: number, cantidad: number) =>
      `Se recibieron ${cantidad} nombres y el máximo por pegado es ${maximo}. Pega los nombres en varias tandas.`,
    anuncioValidacion: (validos: number, conError: number) =>
      `Validación terminada: ${validos} ${validos === 1 ? "válido" : "válidos"} y ${conError} con error.`,
    errorValidacion: "No se pudo validar por un error de comunicación. Reintenta.",
  },
  otorgar: {
    introduccion:
      "Elige a quién, sobre qué objetos y con qué privilegios. Antes de aplicar nada verás qué ítems pueden ejecutarse y por qué.",
    pasoPrincipales: "1. ¿A quién?",
    pasoObjetos: "2. ¿Sobre qué?",
    pasoPrivilegios: "3. ¿Con qué privilegios?",
    pasoRevision: "4. Revisa y confirma",
    principales: "Principals",
    tipoObjeto: "Tipo de objeto",
    catalogo: "Catálogo",
    esquema: "Esquema",
    objetos: "Objetos",
    privilegios: "Privilegios",
    sinPrincipales: "No hay principals en el workspace.",
    sinCatalogos: "No hay catálogos visibles para ti.",
    sinEsquemas: "Este catálogo no tiene esquemas visibles.",
    sinObjetos: "No hay objetos de este tipo en el contenedor elegido.",
    sinPrivilegios: "Este tipo de objeto no tiene privilegios que otorgar.",
    eligeTipoObjeto: "Elige primero el tipo de objeto.",
    previsualizar: "Previsualizar",
    previsualizando: "Previsualizando…",
    limpiar: "Limpiar selección",
    errorCatalogos: "No se pudieron cargar los tipos y privilegios.",
    tiposNoListados: (tipos: string) => `No se pudieron listar: ${tipos}. Puedes escribir o pegar sus nombres.`,
    conmutadorModo: "Forma de elegir los objetos",
    modoExplorar: "Explorar por catálogo",
    modoNombres: "Escribir o pegar nombres",
    avisoCambioModo:
      "Cambiamos a «Escribir o pegar nombres» porque escribiste nombres completos: catálogo y esquema se ocultan y tus fichas se conservan.",
    ayudaModoNombres: (formato: string) => `Escribe o pega el nombre completo de cada objeto (${formato}).`,
    fichasPorCorregir: (cantidad: number) =>
      cantidad === 1
        ? "Hay 1 nombre que corregir o quitar antes de previsualizar."
        : `Hay ${cantidad} nombres que corregir o quitar antes de previsualizar.`,
    quitarFichasInvalidas: "Quitar los nombres por corregir",
    esperandoValidacion: "Esperando a que termine la validación de los nombres…",
    excesoItems: (limite: number, cantidad: number) =>
      `La selección genera ${cantidad} ítems y el límite por solicitud es ${limite}. Reduce principals, objetos o privilegios.`,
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
  gruposTipoObjeto: {
    tablas_vistas: "Tablas / Vistas",
    catalogo: "Catálogo",
    esquema: "Esquema",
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
