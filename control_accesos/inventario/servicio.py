"""Servicio del inventario de privilegios directos (change `fronted-mejorado-revocar`, design.md D4).

Compone las piezas del inventario para un llamante:

- **Plano de datos**: lector de `system.information_schema` con la
  credencial del llamante (o consulta objeto por objeto), filtrado fila a
  fila por el alcance (administrador del metastore: todo; si no, lo que
  posee o administra).
- **Plano de control**: lector de listas de permisos con la identidad de la
  App, limitado a los objetos que el llamante administra.
- **Origen**: índice de la bitácora («App» / «Externo»); si la bitácora no
  es consultable, origen no determinado sin ocultar el inventario, y el fallo
  queda en la bitácora de errores.

Respaldo entre fuentes (design.md D4, hallazgos aprobados el 2026-12-04): si
las vistas de `system` no existen o rechazan al llamante, se consultan objeto
por objeto los objetos candidatos; si el llamante ve un objeto solo por
`MANAGE`, sus privilegios se completan consultando el objeto directamente.

Cada plano se carga por separado (`planos`), de modo que la pantalla puede
mostrar uno mientras el otro sigue cargando.

Lecturas en paralelo (prueba de uso real en Databricks Free: 26 s en serie):
la detección del administrador del metastore, los objetos candidatos de la
bitácora y la lectura de las vistas son independientes y se lanzan a la vez;
el respaldo por candidatos se aplica después, con la lectura ya hecha. Los
propietarios y los titulares de `MANAGE` también se leen a la vez. El cupo de
lecturas simultáneas lo pone el `LimitadorLecturas` compartido con el lector;
el orden de las entradas y de las fuentes fallidas es el mismo que en serie.
"""

import sys

from control_accesos.dominio.enumeraciones import Plano, TipoObjeto
from control_accesos.inventario.alcance import FiltroAlcanceDatos
from control_accesos.inventario.concurrencia import LimitadorLecturas
from control_accesos.inventario.indice_bitacora import ErrorIndiceBitacora
from control_accesos.inventario.lector_uc import LecturaUc, TIPOS_SIN_VISTA_UC
from control_accesos.inventario.modelos import AlcanceDatos, EntradaInventario, OrigenEntrada, ResultadoInventario

PLANOS_TODOS = (Plano.DATOS, Plano.CONTROL)
MODULO_BITACORA_ERRORES = "inventario.servicio"

AVISO_SIN_SYSTEM = (
    "Las vistas de privilegios de system.information_schema no están disponibles para {tipos}: se consultaron "
    "objeto por objeto los objetos candidatos de la bitácora; la consulta no conoce los privilegios otorgados "
    "por fuera de la App sobre otros objetos."
)


class ServicioInventarioPrivilegios:
    """Inventario de privilegios directos visible para un llamante."""

    def __init__(self, lector_uc, lector_control, indice, detector, visibles_uc=None, registrador_errores=None, limitador=None):
        """Inicializa el servicio.

        Args:
            lector_uc (LectorPrivilegiosUc): lector del plano de datos (OBO).
            lector_control (LectorPermisosControl): lector del plano de control.
            indice (IndiceBitacora): origen y objetos candidatos.
            detector (DetectorAdminMetastore): rol de administrador del metastore.
            visibles_uc (Callable[[list], Iterable] | None): filtra, con la
                credencial del llamante, los objetos candidatos del plano de
                datos que puede ver (`name-resolution`).
            registrador_errores: bitácora de errores (opcional).
            limitador (LimitadorLecturas | None): reparte las lecturas
                independientes en paralelo; None las hace en serie.

        Raises:
            ValueError: si falta una pieza.
        """
        if None in (lector_uc, lector_control, indice, detector):
            raise ValueError("El inventario requiere el lector de Unity Catalog, el del plano de control, el índice y el detector.")
        self._lector_uc = lector_uc
        self._lector_control = lector_control
        self._indice = indice
        self._detector = detector
        self._visibles_uc = visibles_uc
        self._registrador_errores = registrador_errores
        self._limitador = limitador if limitador is not None else LimitadorLecturas(1)

    def Consultar(self, identidad_llamante, principal=None, objetos=None, planos=PLANOS_TODOS):
        """Privilegios directos de un principal, de unos objetos, o de ambos.

        Args:
            identidad_llamante (IdentidadLlamante): llamante.
            principal (Principal | None): beneficiario consultado.
            objetos (Iterable[ObjetoSecurable] | None): objetos consultados.
            planos (Iterable[Plano]): planos a cargar.

        Returns:
            ResultadoInventario: entradas, alcance y avisos.

        Raises:
            ValueError: si no se indica ni principal ni objetos.
        """
        if principal is None and not objetos:
            raise ValueError("Indique un principal, uno o varios objetos, o ambos.")
        planos = tuple(planos)
        objetos = list(dict.fromkeys(objetos)) if objetos else None
        objetos_datos = [o for o in objetos if o.plano is Plano.DATOS] if objetos is not None else None
        con_datos = Plano.DATOS in planos and (objetos_datos is None or bool(objetos_datos))

        # Lecturas independientes a la vez: candidatos, rol y vistas de datos.
        tareas = [lambda: self._Candidatos(principal) if principal is not None else ()]
        if con_datos:
            tareas.append(lambda: self._detector.Evaluar(identidad_llamante))
            tareas.append(lambda: self._LeerVistas(principal, objetos_datos))
        candidatos, *de_datos = self._limitador.EnParalelo(tareas)

        grants, fallidas, avisos, no_consultados = [], [], [], []
        alcance, rol_no_determinado = AlcanceDatos.POSEE_O_ADMINISTRA, False
        nombres = {}

        if con_datos:
            determinacion, lectura = de_datos
            rol_no_determinado = not determinacion.determinado
            if determinacion.es_administrador:
                alcance = AlcanceDatos.TODO
            if objetos_datos is None:
                lectura = self._RespaldoPorCandidatos(lectura, principal, [c for c in candidatos if c.plano is Plano.DATOS])
            conocidos = [g.objeto for g in lectura.grants] + list(objetos_datos or ())
            filtro = self._Filtro(identidad_llamante, determinacion.es_administrador, conocidos, fallidas)
            if filtro is not None and objetos_datos:
                lectura = lectura.Combinar(self._CompletarPorManage(filtro, objetos_datos, principal))
            grants.extend(filtro.Filtrar(lectura.grants) if filtro is not None else ())
            fallidas.extend(lectura.fuentes_fallidas)
            avisos.extend(lectura.avisos_incompleto)

        if Plano.CONTROL in planos:
            objetos_control = [o for o in objetos if o.plano is Plano.CONTROL] if objetos is not None else None
            if objetos_control is None or objetos_control:
                lectura = self._lector_control.Leer(
                    identidad_llamante,
                    principal=principal,
                    objetos=objetos_control,
                    candidatos=[c for c in candidatos if c.plano is Plano.CONTROL],
                )
                grants.extend(lectura.grants)
                fallidas.extend(lectura.fuentes_fallidas)
                nombres.update(lectura.nombres)

        for fuente in fallidas:
            no_consultados.extend(fuente.tipos)
        grants = list(dict.fromkeys(grants))
        origenes, origen_no_determinado = self._Origenes(grants)
        return ResultadoInventario(
            entradas=tuple(EntradaInventario.Desde(g, origenes.get(g, OrigenEntrada.NO_DETERMINADO)) for g in grants),
            alcance_datos=alcance,
            fuentes_fallidas=tuple(fallidas),
            tipos_no_consultados=tuple(dict.fromkeys(no_consultados)),
            rol_no_determinado=rol_no_determinado,
            avisos_incompleto=tuple(dict.fromkeys(avisos)),
            origen_no_determinado=origen_no_determinado,
            nombres_objetos=nombres,
        )

    def ObjetosCandidatos(self, identidad_llamante, principal=None, visibles_uc=None):
        """Objetos sugeridos para consultar.

        Con principal: los objetos de sus entradas visibles. Sin principal:
        los objetos con privilegios otorgados por la App, solo los que el
        llamante ve (plano de datos, mediante `visibles_uc`) o administra
        (plano de control); sin `visibles_uc` no se revela ningún objeto del
        plano de datos.

        Args:
            identidad_llamante (IdentidadLlamante): llamante.
            principal (Principal | None): beneficiario.
            visibles_uc (Callable[[list], Iterable] | None): filtra los
                objetos del plano de datos que el llamante puede ver.

        Returns:
            tuple[ObjetoSecurable, ...]: objetos en orden.
        """
        if identidad_llamante is None:
            return ()
        if principal is not None:
            resultado = self.Consultar(identidad_llamante, principal=principal)
            return tuple(dict.fromkeys(e.grant.objeto for e in resultado.entradas))
        candidatos = self._Candidatos(None)
        visibles_uc = visibles_uc or self._visibles_uc
        datos = [c for c in candidatos if c.plano is Plano.DATOS]
        control = [c for c in candidatos if c.plano is Plano.CONTROL]
        permitidos = set(visibles_uc(datos)) if (visibles_uc is not None and datos) else set()
        permitidos.update(self._lector_control.ObjetosAdministrados(identidad_llamante, control) if control else ())
        return tuple(c for c in candidatos if c in permitidos)

    def NombresObjetos(self, objetos):
        """Nombre legible de los objetos del plano de control indicados (tarea 7.11).

        Nunca falla: sin nombre, la pantalla muestra el identificador.

        Args:
            objetos (Iterable[ObjetoSecurable]): objetos de cualquier plano.

        Returns:
            dict[ObjetoSecurable, str]: solo los del plano de control con nombre conocido.
        """
        control = [o for o in dict.fromkeys(objetos) if o.plano is Plano.CONTROL]
        if not control:
            return {}
        try:
            return dict(self._lector_control.NombresDe(control))
        except Exception as excepcion:  # noqa: BLE001 - sin nombre se muestra el identificador
            self._RegistrarError(excepcion, "nombres de los objetos del plano de control")
            return {}

    def InvalidarObjeto(self, objeto):
        """Descarta lo guardado de un objeto tras revocar u otorgar."""
        if objeto.plano is Plano.CONTROL:
            self._lector_control.Invalidar(objeto)

    def _Candidatos(self, principal):
        try:
            return tuple(self._indice.ObjetosCandidatos(principal))
        except ErrorIndiceBitacora as excepcion:
            self._RegistrarError(excepcion, "objetos candidatos del índice de la bitácora")
            return ()

    def _LeerVistas(self, principal, objetos):
        """Lectura del plano de datos por objetos o por principal (sin el respaldo por candidatos)."""
        if objetos is not None:
            return self._lector_uc.LeerPorObjetos(objetos, principal=principal)
        return self._lector_uc.LeerPorPrincipal(principal)

    def _RespaldoPorCandidatos(self, lectura, principal, candidatos):
        """Completa la lectura por principal con la consulta objeto por objeto de los candidatos."""
        # Tipos sin vista y tipos cuya vista rechazó al llamante o falló.
        respaldo = tuple(
            dict.fromkeys((*lectura.tipos_no_cubiertos, *(t for f in lectura.fuentes_fallidas for t in f.tipos)))
        )
        if not respaldo:
            return lectura
        por_objeto = [c for c in candidatos if c.tipo in respaldo]
        if por_objeto:
            lectura = lectura.Combinar(self._lector_uc.ConsultarPorObjeto(por_objeto, principal=principal))
        sin_system = [t for t in respaldo if t not in TIPOS_SIN_VISTA_UC]
        if sin_system:
            nombres = ", ".join(TipoObjeto(t).value for t in sin_system)
            lectura = lectura.Combinar(LecturaUc(avisos_incompleto=(AVISO_SIN_SYSTEM.format(tipos=nombres),)))
        return lectura

    def _Filtro(self, identidad, es_admin, objetos, fallidas):
        """Filtro de alcance para los objetos conocidos (None si no hay ninguno)."""
        objetos = list(dict.fromkeys(objetos))
        if not objetos:
            return None
        if es_admin:
            return FiltroAlcanceDatos(identidad, True, {}, {}, lambda nombres: set())
        fallos_propietarios, fallos_manage = [], []
        propietarios, titulares = self._limitador.EnParalelo(
            [
                lambda: self._lector_uc.LeerPropietarios(objetos, fallos=fallos_propietarios),
                lambda: self._lector_uc.LeerTitularesManage(objetos, fallos=fallos_manage),
            ]
        )
        fallidas.extend(fallos_propietarios + fallos_manage)
        return FiltroAlcanceDatos(identidad, False, propietarios, titulares, self._lector_uc.GruposDelLlamante)

    def _CompletarPorManage(self, filtro, objetos, principal):
        """Consulta directa de los objetos con vista que el llamante ve solo por `MANAGE`.

        Las vistas de `system` pueden no devolverle las filas que otros
        otorgaron; la consulta objeto por objeto respeta el tope y avisa.
        """
        por_objeto = [o for o in objetos if self._lector_uc.TieneVista(o.tipo) and filtro.VisiblePorManage(o)]
        if not por_objeto:
            return LecturaUc()
        return self._lector_uc.ConsultarPorObjeto(por_objeto, principal=principal)

    def _Origenes(self, grants):
        if not grants:
            return {}, False
        try:
            return self._indice.Origenes(grants), False
        except ErrorIndiceBitacora as excepcion:
            self._RegistrarError(excepcion, "origen de los privilegios en el índice de la bitácora")
            return {}, True

    def _RegistrarError(self, excepcion, contexto):
        try:
            if self._registrador_errores is None:
                raise RuntimeError("sin bitácora de errores")
            self._registrador_errores.Registrar(excepcion, modulo=MODULO_BITACORA_ERRORES, contexto=contexto)
        except Exception:  # noqa: BLE001 - la bitácora nunca propaga
            print(f"[INVENTARIO] Falló la consulta de {contexto}: {excepcion}", file=sys.stderr)
