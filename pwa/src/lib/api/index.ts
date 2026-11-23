// Reexporta el cliente HTTP por area: las importaciones `@/lib/api` no cambian (mismo contrato que frontend/src/lib/api/).
export { ApiError, request } from "./cliente";
export * from "./partidos";
export * from "./prediccion";
export * from "./simulador";
export * from "./auth";
export * from "./agente";
export * from "./ops";
export * from "./ligas";
export * from "./lecturas";
