/**
 * Punto de entrada de la interfaz (change fronted-mejorado-base).
 *
 * Carga la tipografía empaquetada, los estilos base y monta la aplicación.
 */
import "@fontsource/inter/400.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "./estilos/base.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";

const ID_CONTENEDOR = "raiz";

const contenedor = document.getElementById(ID_CONTENEDOR);
if (contenedor) {
  createRoot(contenedor).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
