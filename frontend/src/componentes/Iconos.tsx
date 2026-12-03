/**
 * Iconos de trazo de la interfaz. Toman el color del texto que los rodea
 * (`currentColor`), de modo que siguen el tema sin colores propios.
 */
const PROPIEDADES_TRAZO = {
  width: 20,
  height: 20,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
  focusable: false,
} as const;

export function IconoHamburguesa() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M4 6h16M4 12h16M4 18h16" />
    </svg>
  );
}

export function IconoCerrar() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

export function IconoFlecha() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

export function IconoActualizar() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4" />
    </svg>
  );
}

/* Iconos de estado de las fichas del selector (change fronted-mejorado-seleccion). */

export function IconoValido() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M5 12l4 4 10-10" />
    </svg>
  );
}

export function IconoError() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <circle cx="12" cy="12" r="9" />
      <path d="M9 9l6 6M15 9l-6 6" />
    </svg>
  );
}

export function IconoValidando() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  );
}

export function IconoAmbiguo() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.7M12 17h.01" />
    </svg>
  );
}

export function IconoNoVerificable() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M12 3l9 16H3z" />
      <path d="M12 10v4M12 17h.01" />
    </svg>
  );
}

export function IconoEditar() {
  return (
    <svg {...PROPIEDADES_TRAZO}>
      <path d="M4 20h4L19 9l-4-4L4 16z" />
    </svg>
  );
}
