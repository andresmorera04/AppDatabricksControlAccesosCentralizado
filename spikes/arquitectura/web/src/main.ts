/**
 * Frontend trivial del spike de arquitectura (design.md D2).
 *
 * Invoca cada sonda con `fetch` desde el navegador, muestra el resultado y
 * permite descargar la evidencia JSON que la prueba integral verifica. Las
 * rutas son relativas (`api/...`) porque el frontend se compila con base
 * relativa y la App puede servirse bajo cualquier prefijo.
 */

interface ResultadoSonda {
  estado: string;
  [detalle: string]: unknown;
}

const SONDAS: ReadonlyArray<readonly [string, string]> = [
  ["salud", "api/salud"],
  ["encabezado_obo", "api/sondas/encabezado"],
  ["identidad_llamante", "api/sondas/identidad"],
  ["logo_volumen", "api/sondas/logo-volumen"],
  ["logo_abfss", "api/sondas/logo-abfss"],
  ["permisos_warehouse_llamante", "api/sondas/permisos-warehouse-llamante"],
];

async function ejecutarSonda(ruta: string): Promise<ResultadoSonda> {
  try {
    const respuesta = await fetch(ruta, { headers: { Accept: "application/json" } });
    const cuerpo = (await respuesta.json()) as ResultadoSonda;
    return { ...cuerpo, codigo_http: respuesta.status };
  } catch (error) {
    return { estado: "fallo", motivo: String(error) };
  }
}

function pintarFila(nombre: string, resultado: ResultadoSonda): void {
  const fila = document.createElement("tr");
  const { estado, ...detalle } = resultado;
  for (const texto of [nombre, estado, JSON.stringify(detalle)]) {
    const celda = document.createElement("td");
    celda.textContent = texto;
    fila.appendChild(celda);
  }
  document.getElementById("resultados")?.appendChild(fila);
}

async function ejecutarSpike(): Promise<void> {
  const sondas: Record<string, ResultadoSonda> = {};
  for (const [nombre, ruta] of SONDAS) {
    sondas[nombre] = await ejecutarSonda(ruta);
    pintarFila(nombre, sondas[nombre]);
  }
  // Prueba de estáticos: si este script se ejecuta, la página y su recurso
  // compilado llegaron desde dist/. Se registra la ruta del recurso cargado.
  const recurso = document.querySelector<HTMLScriptElement>("script[type=module]")?.src ?? "";
  sondas["estaticos"] = {
    estado: recurso.includes("/assets/") ? "ok" : "fallo",
    recurso_compilado: new URL(recurso, window.location.href).pathname.split("/").slice(-2).join("/"),
  };
  pintarFila("estaticos", sondas["estaticos"]);

  const evidencia = {
    identificador_spike: "spike-arquitectura-fronted-mejorado-base",
    generada: new Date().toISOString(),
    navegador: navigator.userAgent,
    sondas,
  };
  const estadoGeneral = document.getElementById("estado-general");
  if (estadoGeneral) estadoGeneral.textContent = "Sondas terminadas. Descarga la evidencia.";
  const boton = document.getElementById("descargar") as HTMLButtonElement | null;
  if (boton) {
    boton.disabled = false;
    boton.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(evidencia, null, 2)], { type: "application/json" });
      const enlace = document.createElement("a");
      enlace.href = URL.createObjectURL(blob);
      enlace.download = "spike_arquitectura.json";
      enlace.click();
      URL.revokeObjectURL(enlace.href);
    });
  }
}

void ejecutarSpike();
