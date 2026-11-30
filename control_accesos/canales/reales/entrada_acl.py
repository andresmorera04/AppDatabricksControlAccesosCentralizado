"""Contrato de datos del puerto de permisos del plano de control (capability
`compute-grants`).

Define `EntradaAcl`, la unidad de intercambio entre el canal `CanalControlComputo`
y su transporte inyectado, en un módulo libre de toda biblioteca externa: así el
canal y sus pruebas unitarias no cargan el SDK ni biblioteca de conexión alguna,
cumpliendo la regla del proyecto de que la superficie de dominio y los canales
simulados permanezcan desacoplados de los mecanismos concretos de transporte.
"""

from dataclasses import dataclass
from typing import Optional

from control_accesos.dominio.modelos import ObjetoSecurable, Principal
from control_accesos.resolucion.enumeraciones import OrigenPrivilegio


@dataclass(frozen=True)
class EntradaAcl:
    """Una entrada directa de la ACL del objeto: un principal y su nivel.

    Es el contrato de datos que el canal y el transporte intercambian: la
    lectura devuelve una `EntradaAcl` por nivel directo de cada otorgatario, y
    la escritura recibe la lista completa a aplicar. No expone tipos del SDK.

    Attributes:
        principal (Principal): otorgatario de la entrada.
        nivel (str): nivel de permiso directo en forma `CAN_*` (por ejemplo
            `CAN_USE`, `CAN_MANAGE`), tal como lo reporta el workspace.
    """

    principal: Principal
    nivel: str


@dataclass(frozen=True)
class EntradaAclAutoridad:
    """Entrada de la ACL leída para evaluar autoridad (directa o heredada).

    Es un contrato distinto de `EntradaAcl` a propósito: las entradas heredadas
    sirven para decidir quién administra el objeto y NUNCA deben formar parte
    del conjunto que se escribe (change `ui-uso-real`, design.md D3).

    Attributes:
        principal (Principal): otorgatario de la entrada.
        nivel (str): nivel de permiso en su forma canónica.
        heredado (bool): True si la Permissions API lo marca como heredado.
        heredado_de (str | None): objeto del que hereda, si se informa.
    """

    principal: Principal
    nivel: str
    heredado: bool = False
    heredado_de: Optional[str] = None


@dataclass(frozen=True)
class OtorgamientoParaAutoridad:
    """Otorgamiento que un canal reporta para evaluar autoridad.

    Expone los mismos nombres que un `ItemGrant` (principal, privilegio,
    objeto) más el origen, que es lo que consume el resolutor de privilegios.

    Attributes:
        principal (Principal): otorgatario.
        privilegio (str): nivel de permiso.
        objeto (ObjetoSecurable): objeto consultado.
        origen (OrigenPrivilegio): directo o heredado.
        heredado_de (str | None): objeto del que hereda, si se informa.
    """

    principal: Principal
    privilegio: str
    objeto: ObjetoSecurable
    origen: OrigenPrivilegio
    heredado_de: Optional[str] = None
