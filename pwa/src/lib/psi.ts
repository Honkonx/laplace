/** El backend entrega el PSI como un número o como un diccionario por variable (vacío si no hay muestra): se muestra el mayor, nunca «[object Object]». */
export function textoPsi(psi: unknown): string {
  if (typeof psi === "number") return psi.toFixed(2);
  if (psi && typeof psi === "object") {
    const valores = Object.values(psi as Record<string, unknown>).filter((x): x is number => typeof x === "number");
    return valores.length ? `máx. ${Math.max(...valores).toFixed(2)}` : "sin lectura";
  }
  return "—";
}
