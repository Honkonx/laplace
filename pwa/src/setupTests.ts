import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";

// Las esperas asíncronas (`findBy*`, `waitFor`) tienen 1 s por omisión; con la máquina ocupada (la suite del backend corre a la vez) una pantalla con varias cargas no alcanza.
// Es margen de espera, no de aserción: una prueba que de verdad falla sigue fallando, solo tarda más en rendirse.
configure({ asyncUtilTimeout: 4000 });
