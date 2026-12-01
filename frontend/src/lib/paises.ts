/* País (como lo declara la fuente de datos, en inglés o español) → código de bandera de /banderas/<código>.svg (flag-icons, MIT).
   Si el país no se conoce no se inventa una bandera: devuelve null y la pantalla no muestra ninguna. */
const CODIGOS: Record<string, string> = {
  chile: "cl", peru: "pe", argentina: "ar", brazil: "br", brasil: "br", uruguay: "uy", colombia: "co", mexico: "mx", usa: "us", "united states": "us", "estados unidos": "us", "ee uu": "us",
  ecuador: "ec", paraguay: "py", bolivia: "bo", venezuela: "ve", "costa rica": "cr", honduras: "hn", guatemala: "gt", panama: "pa", jamaica: "jm", canada: "ca",
  england: "gb-eng", inglaterra: "gb-eng", scotland: "gb-sct", escocia: "gb-sct", wales: "gb-wls", gales: "gb-wls", "northern ireland": "gb-nir", "irlanda del norte": "gb-nir",
  ireland: "ie", irlanda: "ie", spain: "es", espana: "es", italy: "it", italia: "it", germany: "de", alemania: "de", france: "fr", francia: "fr", portugal: "pt",
  netherlands: "nl", holland: "nl", "paises bajos": "nl", holanda: "nl", belgium: "be", belgica: "be", turkey: "tr", turkiye: "tr", turquia: "tr", greece: "gr", grecia: "gr",
  russia: "ru", rusia: "ru", ukraine: "ua", ucrania: "ua", switzerland: "ch", suiza: "ch", austria: "at", denmark: "dk", dinamarca: "dk", sweden: "se", suecia: "se",
  norway: "no", noruega: "no", finland: "fi", finlandia: "fi", poland: "pl", polonia: "pl", croatia: "hr", croacia: "hr", serbia: "rs", "czech republic": "cz", czechia: "cz",
  "republica checa": "cz", chequia: "cz", slovakia: "sk", eslovaquia: "sk", hungary: "hu", hungria: "hu", romania: "ro", rumania: "ro", bulgaria: "bg", slovenia: "si", eslovenia: "si",
  japan: "jp", japon: "jp", "south korea": "kr", "korea republic": "kr", "corea del sur": "kr", china: "cn", "saudi arabia": "sa", "arabia saudita": "sa", "arabia saudi": "sa",
  "united arab emirates": "ae", uae: "ae", "emiratos arabes unidos": "ae", qatar: "qa", australia: "au", egypt: "eg", egipto: "eg", "south africa": "za", sudafrica: "za",
  morocco: "ma", marruecos: "ma", algeria: "dz", argelia: "dz", tunisia: "tn", tunez: "tn", nigeria: "ng", ghana: "gh", israel: "il", iran: "ir", india: "in", thailand: "th",
  tailandia: "th", indonesia: "id", europe: "eu", europa: "eu", world: "un", mundo: "un", international: "un", internacional: "un",
};

function normalizar(texto: string): string {
  return texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/[^a-z\s-]/g, " ").replace(/\s+/g, " ").trim();
}

export function codigoBandera(pais?: string | null): string | null {
  if (!pais) return null;
  const clave = normalizar(pais);
  if (Object.hasOwn(CODIGOS, clave)) return CODIGOS[clave] as string;
  // Competiciones que la fuente declara como «país»: UEFA es Europa; «International …» (amistosos, selecciones) es del mundo.
  if (clave.startsWith("uefa")) return "eu";
  if (clave.startsWith("international")) return "un";
  return null;
}

export function rutaBandera(codigo: string): string {
  return `/banderas/${codigo}.svg`;
}
