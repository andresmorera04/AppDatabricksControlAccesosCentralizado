# Trazabilidad de las pruebas migradas desde Streamlit

Change `fronted-mejorado-base`, tarea 6.7. Fecha: 2026-12-01.

Las pruebas funcionales de pantalla de Streamlit (`tests/funcionales/*_streamlit.py`) y de humo de la entrada (`test_ui_entrada_smoke.py`) dependen de `streamlit.testing.v1.AppTest` y se retiran en la tarea 10.4. Cada caso tiene aquí su destino:

- **API (en verde):** el comportamiento se verifica ahora por HTTP contra la API.
- **Pantalla (tarea N):** el caso describe solo la presentación (orden de controles, indicadores, limpieza de la selección en la pantalla). Lo cubrirán las pruebas de Vitest o Playwright de esa tarea del frontend.

Ningún caso queda sin destino. Los archivos de destino están en `tests/funcionales/`. Las pruebas de aceptación con `AppTest` se actualizan en la tarea 10.1.

## `test_ui_confirmacion_streamlit.py` (C9)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestPrevisualizacionMixta` | `test_api_previsualizacion_confirmacion.py::TestPrevisualizacionMixtaConMotivos` | API, en verde |
| `TestTodosBloqueadosSinConfirmacion` | `test_api_previsualizacion_confirmacion.py::TestPrevisualizacionTodoBloqueadoSinIdentificador` | API, en verde |
| `TestCambioDeFormularioInvalida` | `test_api_previsualizacion_confirmacion.py::TestFormularioModificadoTrasPrevisualizar` | API, en verde |
| `TestDobleConfirmacionEjecutaUnaSolaVez` | `test_api_previsualizacion_confirmacion.py::TestConfirmacionRepetida` | API, en verde |

## `test_ui_reporte_streamlit.py` (C9)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestReporteConTresEstados` | `test_api_previsualizacion_confirmacion.py::TestReporteConTresEstados` | API, en verde |
| `TestTotalesDelLoteIncluyenCeros` | `test_api_previsualizacion_confirmacion.py::TestTotalesDeUnLote` | API, en verde |

## `test_ui_seleccion_streamlit.py` (C9)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestIdentidadVisible` | `test_api_catalogos.py::TestSesionDevuelveLaIdentidadVisible`; encabezado con la identidad: pantalla (tarea 7.4); pantalla: `Encabezado.test.tsx` «muestra la identidad resuelta del llamante» | API y pantalla, en verde |
| `TestSeleccionDePrincipalTipoObjeto` | `test_api_descubrimiento.py::TestPrincipalesPorTipo` y `::TestObjetosDeUnTipoEnSusContenedores`; controles: pantalla (tarea 8.2); pantalla: `PantallaOtorgar.seleccion.test.tsx` «los principals se listan según el tipo elegido» y «la cascada aparece según se elige y no hay campos de texto libre» | API y pantalla, en verde |
| `TestPrivilegiosExactosDeLaMatriz` | `test_api_catalogos.py::TestPrivilegiosDelTipoSegunLaMatriz` | API, en verde |
| `TestLimpiezaAlCambiarTipo` | Pantalla (tarea 8.2): al cambiar el tipo se descartan objetos y privilegios; `seleccion.test.ts` y `PantallaOtorgar.seleccion.test.tsx` «cambiar el tipo de objeto descarta objetos y privilegios» | Pantalla, en verde |
| `TestDisponibilidadMixta` | `test_api_previsualizacion_confirmacion.py::TestPrevisualizacionMixtaConMotivos` (los dos grupos y sus motivos se presentan en la previsualización) | API, en verde |
| `TestErrorDeDescubrimientoInhabilitaEjecucion` | `test_api_descubrimiento.py::TestFalloDeDescubrimientoDistinguibleYRedactado`; acción deshabilitada: pantalla (tarea 8.2); pantalla: `PantallaOtorgar.seleccion.test.tsx` «un fallo de descubrimiento se muestra y deshabilita la previsualización» | API y pantalla, en verde |

## `test_uso_real_carga_streamlit.py` (ui-uso-real)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestLosPrivilegiosDelTipoElegidoNoEsperanAlListado` | `test_api_catalogos.py::TestPrivilegiosDelTipoSegunLaMatriz` (operación propia, independiente de los listados); petición en paralelo: pantalla (tarea 8.2); pantalla: `PantallaOtorgar.seleccion.test.tsx` «los privilegios del tipo elegido no esperan al listado de objetos e indica que lista» | API y pantalla, en verde |
| `TestSeIndicaQueSeEstaListando` | Pantalla (tarea 8.2): indicador de carga por control; `SeleccionMultiple.test.tsx` «indica que está listando y no se puede abrir» y `SeleccionUnica.test.tsx` «indica que está listando y queda deshabilitada» | Pantalla, en verde |
| `TestLosObjetosSiguenEncimaDeLosPrivilegios` | Pantalla (tarea 8.2): orden de los controles; `PantallaOtorgar.seleccion.test.tsx` «los objetos siguen encima de los privilegios» | Pantalla, en verde |

## `test_uso_real_flujo_streamlit.py` (ui-uso-real)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestPropietarioSinGrantVisibleNoQuedaBloqueado` | `test_api_uso_real.py::TestPropietarioSinGrantVisibleNoQuedaBloqueado` | API, en verde |
| `TestAdministradorNoQuedaBloqueadoEnControl` (4 casos) | `test_api_uso_real.py::TestAdministradorNoQuedaBloqueadoEnControl` (4 casos) | API, en verde |
| `TestSeOfrecenAmbosComputosServerlessConSuNombre` | `test_api_uso_real.py::TestSeOfrecenAmbosComputosServerlessConSuNombre` | API, en verde |
| `TestSeListanLosVolumenesDelEsquema` | `test_api_uso_real.py::TestSeListanLosVolumenesDelEsquema` | API, en verde |
| `TestSeListanLasExternalLocations` | `test_api_uso_real.py::TestSeListanLasExternalLocations` | API, en verde |

## `test_uso_real_motivos_streamlit.py` (ui-uso-real)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestConfirmarEnLaInteraccionSiguienteEjecutaUnaVez` | `test_api_uso_real.py::TestConfirmarEnLaInteraccionSiguienteEjecutaUnaVez` | API, en verde |
| `TestCambiarLaSeleccionInvalidaLaPrevisualizacion` | `test_api_uso_real.py::TestCambiarLaSeleccionInvalidaLaPrevisualizacion` | API, en verde |
| `TestLaSesionNoGuardaCredenciales` | `test_api_uso_real.py::TestLaPrevisualizacionGuardadaNoContieneCredenciales` (el estado vive ahora en el almacén del servidor) | API, en verde |
| `TestSeleccionIncompletaSeExplicaEnEspanol` | `test_api_uso_real.py::TestSeleccionIncompletaSeExplicaEnEspanol` | API, en verde |
| `TestElFalloDeComposicionMuestraElMotivo` | `test_api_uso_real.py::TestElFalloDeComposicionMuestraElMotivo` | API, en verde |
| `TestElFalloTecnicoIdentificaObjetoOperacionYCausa` | `test_api_uso_real.py::TestElFalloTecnicoIdentificaObjetoOperacionYCausa` | API, en verde |
| `TestElRechazoPorAutoridadSeDistingue` | `test_api_uso_real.py::TestElRechazoPorAutoridadSeDistingue` | API, en verde |
| `TestUnFalloDeListadoNoQuedaOcultoPorElSiguiente` | `test_api_uso_real.py::TestUnFalloDeListadoNoQuedaOculto` | API, en verde |

## `test_uso_real_objeto_desaparecido_streamlit.py` (ui-uso-real)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestElObjetoEliminadoSeNombraYNoSeEjecutaNada` | `test_api_uso_real.py::TestElObjetoEliminadoSeNombraYNoSeEjecutaNada` | API, en verde |
| `TestSiDesaparecenTodosTambienSeAvisa` | `test_api_uso_real.py::TestSiDesaparecenTodosTambienSeAvisa` | API, en verde |
| `TestElEsquemaEliminadoNombraSusObjetos` | `test_api_uso_real.py::TestElEsquemaEliminadoNombraSusObjetos` | API, en verde |
| `TestElAvisoNoSeRepiteEnLaSiguienteInteraccion` | `test_api_uso_real.py::TestElAvisoNoSeRepiteEnLaSiguienteInteraccion` | API, en verde |
| `TestQuitarUnObjetoNoAvisa` | `test_api_uso_real.py::TestQuitarUnObjetoNoAvisa` | API, en verde |
| `TestCambiarDeEsquemaNoAvisa` | `test_api_previsualizacion_confirmacion.py::TestConfirmacionEnUnaInteraccionPosterior` (listar entre previsualizar y confirmar no invalida ni avisa); aviso en la pantalla: tarea 8.3; pantalla: el aviso de objeto no disponible solo nace de la respuesta 409 `objeto_no_disponible` (`PantallaOtorgar.revision.test.tsx` «un objeto que desapareció antes de confirmar se nombra en el aviso»), así que navegar entre esquemas no puede provocarlo | API y pantalla, en verde |
| `TestUnFalloDeListadoNoSeConfundeConUnaDesaparicion` | `test_api_uso_real.py::TestUnFalloDeListadoNoSeConfundeConUnaDesaparicion` | API, en verde |

## `test_uso_real_seleccion_streamlit.py` (ui-uso-real)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestNoHayCamposDeTextoLibre` | Pantalla (tarea 8.2): catálogo y esquema solo como listas; `PantallaOtorgar.seleccion.test.tsx` «la cascada aparece según se elige y no hay campos de texto libre» | Pantalla, en verde |
| `TestLaCascadaApareceSegunSeElige` | `test_api_catalogos.py::TestTiposDeObjetoConPlanoYContenedores` (contenedores por tipo); cascada visible: pantalla (tarea 8.2); pantalla: `PantallaOtorgar.seleccion.test.tsx` «la cascada aparece según se elige y no hay campos de texto libre» | API y pantalla, en verde |
| `TestElTipoEsquemaOfreceEsquemasComoSeleccionMultiple` | `test_api_uso_real.py::TestElTipoEsquemaOfreceLosEsquemasDelCatalogo`; selección múltiple: pantalla (tarea 8.2); pantalla: `SeleccionMultiple.test.tsx` «marca y desmarca opciones y muestra lo elegido como fichas» | API y pantalla, en verde |
| `TestUnTipoSinContenedorListaDirectamente` | `test_api_uso_real.py::TestUnTipoSinContenedorListaDirectamente` | API, en verde |
| `TestCambiarElCatalogoDescartaEsquemaYObjetos` | Pantalla (tarea 8.2); `seleccion.test.ts` y `PantallaOtorgar.seleccion.test.tsx` «cambiar el catálogo descarta el esquema y los objetos» | Pantalla, en verde |
| `TestUnContenedorVacioAvisaSinOpcionFicticia` | `test_api_uso_real.py::TestUnContenedorVacioDevuelveListaVacia`; aviso: pantalla (tarea 8.2); pantalla: `PantallaOtorgar.seleccion.test.tsx` «un contenedor vacío lo avisa sin opción ficticia» | API y pantalla, en verde |
| `TestLosPrincipalesSeFiltranPorTipo` | `test_api_uso_real.py::TestLosPrincipalesSeFiltranPorTipo` | API, en verde |
| `TestUnTipoDePrincipalSinOpcionesAvisa` | `test_api_uso_real.py::TestUnTipoDePrincipalSinOpcionesDevuelveListaVacia`; aviso: pantalla (tarea 8.2); pantalla: `PantallaOtorgar.seleccion.test.tsx` «un tipo de principal sin opciones lo avisa» | API y pantalla, en verde |
| `TestElPrincipalElegidoSeUsaEnTodosLosItems` | `test_api_uso_real.py::TestElPrincipalElegidoSeUsaEnTodosLosItems` | API, en verde |

## `test_ui_entrada_smoke.py` (C9)

| Caso antiguo | Destino | Estado |
|---|---|---|
| `TestEntradaDelgadaSeImportaSinEjecutar` | `test_api_entrada_smoke.py` (tarea 9.2): importar `app` no arranca el servidor; `test_api_entrada_smoke.py::TestImportarLaEntradaNoArrancaElServidor` | API, en verde |
| `TestAppNoEjecutaStreamlitAlImportarse` | `test_ui_proveedor_identidad_obo.py::TestPaqueteDeLaAplicacionNoImportaStreamlit` y `test_api_entrada_smoke.py` (tarea 9.2); `test_api_entrada_smoke.py::TestLaEntradaNoImportaStreamlit` | API, en verde |
| `TestComposicionNoImportaPyspark` | `test_api_entrada_smoke.py` (tarea 9.2): la composición del API no importa `pyspark`; `test_api_entrada_smoke.py::TestLaComposicionDelApiNoImportaPyspark` | API, en verde |

## Resumen

| Origen | Funciones de prueba | Destino en verde |
|---|---|---|
| Funcionales de Streamlit | 44 (47 casos, contando los 4 parametrizados) | Todas: comportamiento en el API (`tests/funcionales/test_api_*.py`) y presentación en Vitest o Playwright (`frontend/src`, `frontend/e2e`) |
| Humo de la entrada | 3 | Todas, en `test_api_entrada_smoke.py` |

Estado al 2026-12-01 (tarea 10.1): ningún caso queda pendiente; Streamlit puede retirarse (tarea 10.4).

## Integrales `free` de la UI (tarea 10.2)

Las integrales recorren ahora el API de la App desplegada (`soporte_ui_integral.ApiDesplegada`, con el token del perfil CLI a través del proxy de Databricks Apps) en lugar de la pantalla de `AppTest`. El caso del llamante sin autoridad usa el API construido en local (`ApiLocal`) con las credenciales del service principal restringido, que no puede pasar por el proxy de la App.

| Caso antiguo | Destino | Cambio de comportamiento |
|---|---|---|
| `test_ui_despliegue_andresfree.py::TestBundleEmpaquetadoCoherente` | Mismo nombre: `python app.py`, salud en `/api/salud`, FastAPI y uvicorn en el runtime | Entrada FastAPI |
| `test_ui_despliegue_andresfree.py::TestHealthCheckDeLaApp` | `::TestHealthCheckYFrontendServidosPorLaApp` (salud y raíz con el frontend compilado, por el proxy) | Antes `/_stcore/health` sin autenticación |
| `test_ui_ejecucion_uno_a_uno_andresfree.py` (2) | Mismos nombres, por el API; el privilegio incompatible responde 422 `solicitud_no_valida` | — |
| `test_ui_ejecucion_lotes_andresfree.py::TestUnoANParcialConUnaTablaInexistente` | `::TestUnaTablaInexistenteSeRechazaAlConfirmarSinOtorgarNada` | El API comprueba la disponibilidad al confirmar: 409 `objeto_no_disponible`, nada se otorga |
| `test_ui_ejecucion_lotes_andresfree.py::TestUnoANEnControlParcialConUnObjetoInexistente` | `::TestUnObjetoDeControlInexistenteSeRechazaAlConfirmarSinTocarLaAcl` | Ídem en el plano de control |
| Resto de `test_ui_ejecucion_lotes_andresfree.py` (5) | Mismos nombres, por el API; los eventos se leen de la bitácora real | — |
| `test_ui_uso_real_andresfree.py` (7 casos) | Mismos nombres; los casos comparten `soporte_ui_integral.Caso*` con Azure | — |

## Aceptación (tarea 10.1)

- Nuevas, 1:1 con las specs del change: `test_aceptacion_app_web_api.py` (16), `test_aceptacion_ui_navigation.py` (12) y `test_aceptacion_ui_branding.py` (28 escenarios, 30 casos). Los escenarios de presentación se aceptan cuando las pruebas de Vitest y Playwright que los cubren existen y pasan (`tests/aceptacion/_soporte_frontend.py`, que ejecuta ambas suites una vez por sesión).
- `test_aceptacion_grant_management_ui.py`: los tres escenarios de confirmación dejan `EstadoSesionGrantsUi` y se recorren por el API; se añaden los 6 escenarios nuevos de confirmación y los 6 de los requisitos añadidos.
- `test_aceptacion_ui_uso_real.py`: los escenarios de pantalla (`AppTest`) se recorren por el API con `MontarApiReal`; 124 casos antes y después. La parte puramente visual de 9 escenarios queda nombrada en la prueba con la prueba del frontend que la cubre.
- Defectos encontrados al escribirlas y corregidos con TDD: el mensaje de una lista por encima del límite no indicaba la cantidad recibida (`control_accesos/api/esquemas.py`), y el servicio de identidad registraba el fallo sin redactar una credencial contenida en su mensaje (`control_accesos/autenticacion/servicio.py`).

## Integrales de Azure (tareas 11.2 y 11.4)

- `test_api_spike_arquitectura_andresazuredev.py` (nuevo): las sondas del gate contra `securitymanager` en Azure; escribe `spike_arquitectura_azure.json`.
- Los cinco gemelos de la UI usan el soporte del API con los mismos criterios que Free: el objeto inexistente se rechaza con 409 al confirmar (antes: resultado parcial) y el 1 a 1 comprueba el evento por ítem en la bitácora real.
- `CasoSinAutoridad` (compartido con Free): el llamante restringido no ve el catálogo efímero, así que el API rechaza la confirmación con 409 `objeto_no_disponible` sin ejecutar; antes se esperaba el `PERMISSION_DENIED` de Unity Catalog al ejecutar.

