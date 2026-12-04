/**
 * Heurísticas para trabajar con archivos de PUMA sin schema documentado.
 *
 * - `detectarArchivo`: busca en la respuesta de movimiento-archivo el contenido en base64
 *   (o data URI) y, si están, el nombre y el mime declarados.
 * - `tipoPorContenido`: decide el tipo REAL mirando los primeros bytes. La vista previa usa
 *   solo esto, nunca el mime que declara PUMA: así un HTML disfrazado de PDF no se ejecuta
 *   dentro de la app (un blob: hereda el origen de la página).
 * - `encontrarArchivos`: recorre la respuesta de movimientos buscando referencias a
 *   archivos (objetos con `id_archivo`, como los parámetros de la API).
 */

export interface ArchivoDetectado {
  bytes: Uint8Array
  nombre: string | null
  mimeDeclarado: string | null
  /** Ruta del campo de donde salió el contenido, p. ej. "data.contenido". */
  campo: string
}

export type TipoPrevisualizable = "application/pdf" | "image/png" | "image/jpeg" | "image/gif" | "image/webp"

const MIN_BASE64 = 64
const BASE64_RE = /^[A-Za-z0-9+/\r\n]+={0,2}$/
const DATA_URI_RE = /^data:([\w.+-]+\/[\w.+-]+)?(;[\w-]+=[^;,]+)*;base64,/i
const CLAVE_NOMBRE = /(^|_)(nombre|filename|file_name|name|nombre_archivo)$/i
const CLAVE_MIME = /(mime|content_?type|tipo_?mime|mimetype)/i

export function detectarArchivo(datos: unknown): ArchivoDetectado | null {
  let mejor: { b64: string; mime: string | null; campo: string } | null = null
  let nombre: string | null = null
  let mimeDeclarado: string | null = null

  const visitar = (v: unknown, ruta: string, clave: string) => {
    if (typeof v === "string") {
      if (!nombre && CLAVE_NOMBRE.test(clave) && /\.\w{2,5}$/.test(v)) nombre = v
      if (!mimeDeclarado && CLAVE_MIME.test(clave) && v.includes("/")) mimeDeclarado = v
      const candidato = comoBase64(v)
      if (candidato && (!mejor || candidato.b64.length > mejor.b64.length))
        mejor = { ...candidato, campo: ruta }
      return
    }
    if (Array.isArray(v)) v.forEach((x, i) => visitar(x, `${ruta}[${i}]`, clave))
    else if (typeof v === "object" && v !== null)
      for (const [k, x] of Object.entries(v)) visitar(x, ruta ? `${ruta}.${k}` : k, k)
  }
  visitar(datos, "", "")

  const elegido = mejor as { b64: string; mime: string | null; campo: string } | null
  if (!elegido) return null
  const bytes = decodificar(elegido.b64)
  if (!bytes) return null
  return {
    bytes,
    nombre,
    mimeDeclarado: mimeDeclarado ?? elegido.mime,
    campo: elegido.campo,
  }
}

function comoBase64(s: string): { b64: string; mime: string | null } | null {
  const uri = DATA_URI_RE.exec(s)
  if (uri) return { b64: s.slice(uri[0].length), mime: uri[1] ?? null }
  if (s.length >= MIN_BASE64 && s.length % 4 === 0 && BASE64_RE.test(s)) return { b64: s, mime: null }
  return null
}

function decodificar(b64: string): Uint8Array | null {
  try {
    const bin = atob(b64.replace(/\s+/g, ""))
    const bytes = new Uint8Array(bin.length)
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
    return bytes
  } catch {
    return null
  }
}

function empiezaCon(bytes: Uint8Array, firma: number[], desde = 0): boolean {
  return firma.every((b, i) => bytes[desde + i] === b)
}

export function tipoPorContenido(bytes: Uint8Array): TipoPrevisualizable | null {
  if (empiezaCon(bytes, [0x25, 0x50, 0x44, 0x46, 0x2d])) return "application/pdf" // %PDF-
  if (empiezaCon(bytes, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) return "image/png"
  if (empiezaCon(bytes, [0xff, 0xd8, 0xff])) return "image/jpeg"
  if (empiezaCon(bytes, [0x47, 0x49, 0x46, 0x38])) return "image/gif" // GIF8
  if (empiezaCon(bytes, [0x52, 0x49, 0x46, 0x46]) && empiezaCon(bytes, [0x57, 0x45, 0x42, 0x50], 8))
    return "image/webp" // RIFF....WEBP
  return null
}

const EXTENSION: Record<TipoPrevisualizable, string> = {
  "application/pdf": "pdf",
  "image/png": "png",
  "image/jpeg": "jpg",
  "image/gif": "gif",
  "image/webp": "webp",
}

export function nombreDescarga(a: ArchivoDetectado, tipo: TipoPrevisualizable | null): string {
  if (a.nombre) return a.nombre
  return `archivo-puma.${tipo ? EXTENSION[tipo] : "bin"}`
}

export function formatearTamano(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

// ----------------------------------------------------------------------
// Referencias a archivos dentro de la respuesta de movimientos
// ----------------------------------------------------------------------

export interface ReferenciaArchivo {
  idMovimiento: string
  idArchivo: string
  principal: boolean
  idNotificacion: string | null
  etiqueta: string
}

const CLAVES_ETIQUETA = ["nombre", "nombre_archivo", "filename", "descripcion", "titulo", "tipo"]

function texto(v: unknown): string | null {
  if (typeof v === "string" && v.trim()) return v.trim()
  if (typeof v === "number") return String(v)
  return null
}

/**
 * Busca objetos con `id_archivo`. El `id_expediente_movimiento` puede estar en el mismo
 * objeto o en uno que lo contenga (un movimiento con su lista de archivos).
 */
export function encontrarArchivos(datos: unknown): ReferenciaArchivo[] {
  const res: ReferenciaArchivo[] = []
  const vistos = new Set<string>()

  const visitar = (v: unknown, idMovHeredado: string | null, etiquetaMov: string | null) => {
    if (Array.isArray(v)) {
      v.forEach((x) => visitar(x, idMovHeredado, etiquetaMov))
      return
    }
    if (typeof v !== "object" || v === null) return
    const o = v as Record<string, unknown>
    const idMov = texto(o.id_expediente_movimiento) ?? idMovHeredado
    const etiquetaPropia = CLAVES_ETIQUETA.map((k) => texto(o[k])).find(Boolean) ?? null
    const idArchivo = texto(o.id_archivo)

    if (idMov && idArchivo) {
      const clave = `${idMov}/${idArchivo}`
      if (!vistos.has(clave)) {
        vistos.add(clave)
        const p = o.es_archivo_principal
        res.push({
          idMovimiento: idMov,
          idArchivo,
          principal: p === true || p === 1 || p === "1" || p === "true",
          idNotificacion: texto(o.id_notificacion),
          etiqueta: etiquetaPropia ?? etiquetaMov ?? `Archivo ${idArchivo}`,
        })
      }
    }
    for (const x of Object.values(o))
      if (typeof x === "object" && x !== null) visitar(x, idMov, etiquetaPropia ?? etiquetaMov)
  }

  visitar(datos, null, null)
  return res
}
