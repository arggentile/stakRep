"use client"

import { useEffect, useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  KeyRound,
  Loader2,
  ShieldCheck,
  XCircle,
} from "lucide-react"
import { toast } from "sonner"
import {
  descargarArchivoFirma,
  ETIQUETA_CARPETA,
  ETIQUETA_DOCUMENTO,
  firmaApi,
  type CarpetaFirma,
  type EstadoCarpeta,
  type EstadoDocumento,
  type TokenFirma,
} from "@/lib/firma"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

/** Cada cuánto se consulta la carpeta mientras el firmador trabaja. */
const INTERVALO_MS = 3000

const VARIANTE_CARPETA: Record<EstadoCarpeta, "info" | "exito" | "neutro" | "advertencia"> = {
  pendiente: "info",
  completada: "exito",
  cancelada: "neutro",
  expirada: "advertencia",
}

const VARIANTE_DOC: Record<EstadoDocumento, "neutro" | "exito" | "destructive"> = {
  pendiente: "neutro",
  firmado: "exito",
  error: "destructive",
}

export function BadgeCarpeta({ estado }: { estado: EstadoCarpeta }) {
  return <Badge variant={VARIANTE_CARPETA[estado]}>{ETIQUETA_CARPETA[estado]}</Badge>
}

function copiar(texto: string, que: string) {
  navigator.clipboard
    .writeText(texto)
    .then(() => toast.success(`${que} copiado`))
    .catch(() => toast.error("No se pudo copiar al portapapeles"))
}

function Dato({ titulo, valor, ocultar }: { titulo: string; valor: string; ocultar?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <div className="min-w-0 flex-1">
        <div className="text-xs font-medium text-muted-foreground">{titulo}</div>
        <div className="truncate font-mono text-xs" title={ocultar ? undefined : valor}>
          {ocultar ? `${valor.slice(0, 24)}…${valor.slice(-8)}` : valor}
        </div>
      </div>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        aria-label={`Copiar ${titulo}`}
        onClick={() => copiar(valor, titulo)}
      >
        <Copy />
      </Button>
    </div>
  )
}

interface Props {
  carpetaId: string | null
  /** Token recién emitido. Al reabrir una carpeta no se conoce: hay que reemitirlo. */
  token: TokenFirma | null
  onClose: () => void
}

/**
 * Sesión de firma en curso: datos para el firmador externo (carpeta, URL, token) y estado de
 * cada documento. Mientras la carpeta está pendiente se consulta cada 3 s.
 */
export function CarpetaDialog({ carpetaId, token: tokenInicial, onClose }: Props) {
  const qc = useQueryClient()
  const [token, setToken] = useState<TokenFirma | null>(tokenInicial)
  const estadoPrevio = useRef<EstadoCarpeta | null>(null)

  useEffect(() => setToken(tokenInicial), [tokenInicial, carpetaId])

  const { data: carpeta } = useQuery<CarpetaFirma>({
    queryKey: ["firma-carpeta", carpetaId],
    queryFn: () => firmaApi.carpeta(carpetaId!),
    enabled: carpetaId != null,
    refetchInterval: (q) => (q.state.data?.estado === "pendiente" ? INTERVALO_MS : false),
  })

  // Al pasar de "pendiente" a otro estado, avisar y refrescar los listados.
  useEffect(() => {
    if (!carpeta) return
    const previo = estadoPrevio.current
    estadoPrevio.current = carpeta.estado
    if (previo === "pendiente" && carpeta.estado !== "pendiente") {
      qc.invalidateQueries({ queryKey: ["firma-escritos"] })
      qc.invalidateQueries({ queryKey: ["firma-carpetas"] })
      if (carpeta.estado === "completada") {
        const firmados = carpeta.documentos.filter((d) => d.estado === "firmado").length
        toast.success(`Firma terminada: ${firmados} de ${carpeta.documentos.length} documentos`)
      }
    }
  }, [carpeta, qc])

  const reemitir = useMutation({
    mutationFn: () => firmaApi.reemitirToken(carpetaId!),
    onSuccess: (t) => {
      setToken(t)
      toast.success("Token nuevo generado; el anterior ya no sirve")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const cancelar = useMutation({
    mutationFn: () => firmaApi.cancelar(carpetaId!),
    onSuccess: (c) => {
      qc.setQueryData(["firma-carpeta", carpetaId], c)
      qc.invalidateQueries({ queryKey: ["firma-escritos"] })
      qc.invalidateQueries({ queryKey: ["firma-carpetas"] })
      toast.success("Carpeta cancelada")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const pendiente = carpeta?.estado === "pendiente"
  const firmados = carpeta?.documentos.filter((d) => d.estado === "firmado").length ?? 0

  return (
    <Dialog open={carpetaId != null} onOpenChange={(abierto) => !abierto && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShieldCheck className="size-5 text-primary" />
            Carpeta de firma
            {carpeta && <BadgeCarpeta estado={carpeta.estado} />}
          </DialogTitle>
          <DialogDescription>
            {pendiente
              ? "Abrí el firmador con tu certificado (se baja un archivo .cp-sign: abrilo con doble clic). Esta pantalla se actualiza sola cuando suba los documentos firmados."
              : "Resultado de la sesión de firma."}
          </DialogDescription>
        </DialogHeader>

        {!carpeta ? (
          <div className="flex justify-center py-10">
            <Loader2 className="size-6 animate-spin text-muted-foreground" />
          </div>
        ) : (
          <div className="space-y-5">
            {pendiente && (
              <section className="space-y-3 rounded-lg border bg-muted/40 p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">Datos para el firmador</h3>
                  <span className="text-xs text-muted-foreground">
                    Vence {formatDateTime(carpeta.expires_at)}
                  </span>
                </div>
                <Dato titulo="Carpeta" valor={carpeta.id} />
                {token ? (
                  <>
                    <Dato titulo="URL del servidor" valor={token.api_url} />
                    <Dato titulo="Token" valor={token.token} ocultar />
                    <div className="flex flex-wrap gap-2 pt-1">
                      {token.archivo_firma && (
                        <Button onClick={() => descargarArchivoFirma(token)}>
                          <Download />
                          Abrir firmador
                        </Button>
                      )}
                      {!token.archivo_firma && token.url_firmador && (
                        <Button asChild>
                          <a href={token.url_firmador}>
                            <ExternalLink />
                            Abrir firmador
                          </a>
                        </Button>
                      )}
                      <Button
                        variant="outline"
                        onClick={() =>
                          copiar(
                            JSON.stringify(
                              { api: token.api_url, carpeta_id: carpeta.id, token: token.token },
                              null,
                              2,
                            ),
                            "Datos",
                          )
                        }
                      >
                        <Copy />
                        Copiar todo
                      </Button>
                    </div>
                  </>
                ) : (
                  <div className="flex flex-wrap items-center gap-3">
                    <p className="text-sm text-muted-foreground">
                      El token solo se muestra al crearlo. Generá uno nuevo para seguir firmando.
                    </p>
                    <Button
                      variant="outline"
                      onClick={() => reemitir.mutate()}
                      disabled={reemitir.isPending}
                    >
                      {reemitir.isPending ? <Loader2 className="animate-spin" /> : <KeyRound />}
                      Generar token
                    </Button>
                  </div>
                )}
                <p className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Loader2 className="size-3 animate-spin" />
                  Esperando al firmador…
                </p>
              </section>
            )}

            <section className="space-y-2">
              <h3 className="text-sm font-semibold">
                Documentos ({firmados}/{carpeta.documentos.length} firmados)
              </h3>
              <ul className="divide-y rounded-lg border">
                {carpeta.documentos.map((d) => (
                  <li key={d.escrito_id} className="flex items-start gap-3 px-3 py-2">
                    {d.estado === "firmado" ? (
                      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-600" />
                    ) : d.estado === "error" ? (
                      <XCircle className="mt-0.5 size-4 shrink-0 text-destructive" />
                    ) : (
                      <span className="mt-1.5 size-2 shrink-0 rounded-full bg-muted-foreground/40" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="text-sm">
                        <span className="font-mono text-xs">{d.referencia}</span>{" "}
                        <span className="font-medium">{d.asunto}</span>
                      </div>
                      {d.error && <div className="text-xs text-destructive">{d.error}</div>}
                    </div>
                    <Badge variant={VARIANTE_DOC[d.estado]}>{ETIQUETA_DOCUMENTO[d.estado]}</Badge>
                  </li>
                ))}
              </ul>
            </section>

            {carpeta.certificado_cn && (
              <section className="space-y-1 rounded-lg border p-3 text-sm">
                <h3 className="font-semibold">Certificado usado</h3>
                <div>{carpeta.certificado_cn}</div>
                <div className="text-xs text-muted-foreground">
                  Serie {carpeta.certificado_serial ?? "—"} · Emisor{" "}
                  {carpeta.certificado_emisor ?? "—"}
                </div>
                <div className="break-all font-mono text-xs text-muted-foreground">
                  {carpeta.certificado_huella}
                </div>
              </section>
            )}
          </div>
        )}

        <DialogFooter>
          {pendiente && (
            <Button
              variant="outline"
              onClick={() => cancelar.mutate()}
              disabled={cancelar.isPending}
            >
              Cancelar carpeta
            </Button>
          )}
          <Button variant={pendiente ? "secondary" : "default"} onClick={onClose}>
            Cerrar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
