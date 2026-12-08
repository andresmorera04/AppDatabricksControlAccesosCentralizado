/**
 * Rutas del API que consume la interfaz (change fronted-mejorado-base, D3).
 *
 * Salen del atributo `api` de `config/app_properties.json`: solo se importa
 * ese atributo, de modo que el resto de la configuración del servidor no
 * llega al frontend compilado. Las rutas son relativas al documento para que
 * la interfaz funcione bajo cualquier prefijo de publicación de la App.
 */
import { api } from "../../../config/app_properties.json";

function rutaRelativa(...partes: string[]): string {
  return partes.join("").replace(/^\/+/, "");
}

export const RUTAS_API = {
  salud: rutaRelativa(api.prefijo, api.ruta_salud),
  sesion: rutaRelativa(api.prefijo, api.ruta_sesion),
  marca: rutaRelativa(api.prefijo, api.ruta_marca),
  logo: rutaRelativa(api.prefijo, api.ruta_logo),
  tiposObjeto: rutaRelativa(api.prefijo, api.ruta_tipos_objeto),
  privilegios: rutaRelativa(api.prefijo, api.ruta_privilegios),
  principales: rutaRelativa(api.prefijo, api.ruta_principales),
  catalogos: rutaRelativa(api.prefijo, api.ruta_catalogos),
  esquemas: rutaRelativa(api.prefijo, api.ruta_esquemas),
  objetos: rutaRelativa(api.prefijo, api.ruta_objetos),
  // Selección por nombres (change fronted-mejorado-seleccion).
  gruposTipoObjeto: rutaRelativa(api.prefijo, api.ruta_grupos_tipo_objeto),
  privilegiosGrupo: rutaRelativa(api.prefijo, api.ruta_privilegios_grupo),
  reglasSeleccion: rutaRelativa(api.prefijo, api.ruta_reglas_seleccion),
  resolucionPrincipales: rutaRelativa(api.prefijo, api.ruta_resolucion_principales),
  resolucionObjetos: rutaRelativa(api.prefijo, api.ruta_resolucion_objetos),
  busquedaPrincipales: rutaRelativa(api.prefijo, api.ruta_busqueda_principales),
  busquedaObjetos: rutaRelativa(api.prefijo, api.ruta_busqueda_objetos),
  previsualizacion: rutaRelativa(api.prefijo, api.ruta_previsualizacion),
  confirmacion: rutaRelativa(api.prefijo, api.ruta_confirmacion),
  // Revocar accesos (change fronted-mejorado-revocar).
  inventario: rutaRelativa(api.prefijo, api.ruta_inventario),
  objetosCandidatos: rutaRelativa(api.prefijo, api.ruta_objetos_candidatos),
  resolucionObjetosSinTipo: rutaRelativa(api.prefijo, api.ruta_resolucion_objetos_sin_tipo),
  clasificacionRevocacion: rutaRelativa(api.prefijo, api.ruta_clasificacion_revocacion),
  confirmacionRevocacion: rutaRelativa(api.prefijo, api.ruta_confirmacion_revocacion),
  reglasRevocacion: rutaRelativa(api.prefijo, api.ruta_reglas_revocacion),
} as const;
