/**
 * Configuración de ESLint del frontend (change fronted-mejorado-base,
 * design.md D11, tarea 3.4).
 *
 * Hace cumplir automáticamente la convención híbrida de TypeScript aprobada:
 * - variables y funciones en camelCase; componentes, tipos e interfaces en
 *   PascalCase; hooks `useX` (camelCase); constantes en MAYUSCULAS_CON_GUIONES;
 * - los nombres de propiedades no se restringen: los campos del API llegan en
 *   snake_case, tal como los emite Python, sin capa de conversión;
 * - prohibición de literales de color y de familia tipográfica: colores y
 *   familias salen del tema resuelto (variables de estilo, design.md D7).
 *
 * El lint forma parte de la compilación (`npm run compilar`) y de la suite:
 * cualquier advertencia hace fallar la verificación (`--max-warnings 0`).
 */
import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import tseslint from "typescript-eslint";

// Expresión de un color literal: hexadecimal (#rgb, #rrggbb, #rrggbbaa) o
// notación funcional (rgb, rgba, hsl, hsla, hwb, lab, lch, oklab, oklch).
const PATRON_COLOR_LITERAL =
  "/(^|[^\\w&])#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\\b|\\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch)\\s*\\(/";

const MENSAJE_COLOR =
  "Color literal prohibido: usa las variables de estilo del tema (design.md D7).";
const MENSAJE_FAMILIA =
  "Familia tipográfica literal prohibida: usa las variables de estilo del tema (design.md D7).";

export default tseslint.config(
  {
    ignores: ["dist/**", "node_modules/**", "test-results/**", "playwright-report/**"],
  },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["error", { allowConstantExport: true }],
      "@typescript-eslint/naming-convention": [
        "error",
        { selector: "default", format: ["camelCase"], leadingUnderscore: "allow" },
        { selector: "import", format: null },
        {
          selector: "variable",
          modifiers: ["const"],
          format: ["camelCase", "UPPER_CASE", "PascalCase"],
        },
        { selector: "variable", format: ["camelCase"] },
        { selector: "function", format: ["camelCase", "PascalCase"] },
        { selector: "parameter", format: ["camelCase"], leadingUnderscore: "allow" },
        { selector: "typeLike", format: ["PascalCase"] },
        { selector: "enumMember", format: ["UPPER_CASE"] },
        {
          selector: [
            "objectLiteralProperty",
            "objectLiteralMethod",
            "typeProperty",
            "typeMethod",
            "classProperty",
          ],
          format: null,
        },
      ],
      "no-restricted-syntax": [
        "error",
        { selector: `Literal[value=${PATRON_COLOR_LITERAL}]`, message: MENSAJE_COLOR },
        { selector: `TemplateElement[value.raw=${PATRON_COLOR_LITERAL}]`, message: MENSAJE_COLOR },
        {
          selector: "Property[key.name='fontFamily'] > :matches(Literal, TemplateLiteral)",
          message: MENSAJE_FAMILIA,
        },
      ],
    },
  },
  {
    // Las pruebas usan colores literales como DATOS de entrada (por ejemplo,
    // un tema simulado). No son estilos de la interfaz ni se compilan en el
    // frontend, así que la prohibición de colores no les aplica; las reglas
    // de nombres sí.
    files: ["**/*.test.{ts,tsx}", "e2e/**/*.ts"],
    rules: {
      "no-restricted-syntax": "off",
    },
  },
);
