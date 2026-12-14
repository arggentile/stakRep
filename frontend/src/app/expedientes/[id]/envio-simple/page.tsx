"use client"

import { Suspense, use, useEffect, useRef, useState } from "react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { Controller, useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { AlertTriangle, FileCheck2, Info, Loader2, Paperclip, Send, X } from "lucide-react"
import { toast } from "sonner"
import { ApiError, type Attachment } from "@/lib/api"
import { ACCEPT_ADJUNTOS, adjuntosApi } from "@/lib/adjuntos"
import {
  enviosPumaApi,
  HEADER_ENVIO_PUMA,
  type EnvioPuma,
} from "@/lib/envios-puma"
import { expedientesApi, type Expediente } from "@/lib/expedientes"
import { firmaApi, type FirmaEscrito } from "@/lib/firma"
import { movimientosApi, type Movimiento } from "@/lib/movimientos"
import { tiposMovimiento, type TipoMovimientoPuma } from "@/lib/puma"
import { useRequireAuth } from "@/lib/use-require-auth"
import { useUsuarioActual } from "@/lib/use-usuario-actual"
import { formatBytes, formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FieldError, Label, Select, Textarea } from "@/components/ui/input"
import { SelectOrganismo } from "@/components/puma/select-organismo"
import { SelectOrganismoHabilitado } from "@/components/puma/select-organismo-habilitado"
import { SelectEmpleados } from "@/components/puma/select-empleados"
import { EnvioPumaDialog, EstadoEnvioBadge } from "@/components/envios-puma/envios-puma"

const organismo = z.object({ id: z.string(), descripcion: z.string() })

const schema = z.object({
  organismo: organismo.nullable(),
  con_acceso: organismo.nullable(),
  id_tipo_movimiento: z.string().min(1, "Elegí un tipo de escrito"),
  descripcion: z.string().trim().max(2000, "Máximo 2000 caracteres"),
  pronto_despacho: z.boolean(),
  firmantes: z.array(z.object({ id: z.string(), nombre: z.string() })).min(1, "Elegí al menos un firmante"),
  adjuntos_guardados: z.array(z.number()),
}).superRefine((v, ctx) => {
  if (!v.organismo)
    ctx.addIssue({ code: "custom", path: ["organismo"], message: "Elegí un organismo" })
})

type Form = z.infer<typeof schema>

const claseArchivo =
  "block w-full text-sm text-muted-foreground file:mr-4 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100 disabled:opacity-50"

export default function EnvioSimplePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  // useSearchParams necesita un Suspense alrededor en Next 15.
  return (
    <Suspense fallback={<p className="text-muted-foreground">Cargando…</p>}>
      <EnvioSimple expedienteId={Number(id)} />
    </Suspense>
  )
}

function EnvioSimple({ expedienteId }: { expedienteId: number }) {
  const token = useRequireAuth()
  const idMovimiento = useSearchParams().get("movimiento")

  const expediente = useQuery<Expediente>({
    queryKey: ["expediente", expedienteId],
    queryFn: () => expedientesApi.obtener(expedienteId),
    enabled: !!token,
    retry: false,
  })
  const movimiento = useQuery<Movimiento>({
    queryKey: ["movimiento", idMovimiento],
    queryFn: () => movimientosApi.obtener(idMovimiento!),
    enabled: !!token && !!idMovimiento,
    retry: false,
  })
  // Envíos anteriores del movimiento: si ya se envió, no se reenvía (como el Yii).
  const previos = useQuery({
    queryKey: ["envios-puma", "movimiento", idMovimiento],
    queryFn: () => enviosPumaApi.listar({ idMovimiento: idMovimiento!, limit: 20, offset: 0 }),
    enabled: !!token && !!idMovimiento,
  })

  if (!token || expediente.isLoading || (idMovimiento && (movimiento.isLoading || previos.isLoading)))
    return <p className="text-muted-foreground">Cargando…</p>
  if (!expediente.data) return <p className="text-muted-foreground">Expediente no encontrado.</p>
  if (idMovimiento && (!movimiento.data || movimiento.data.id_expediente !== expedienteId))
    return <p className="text-muted-foreground">Movimiento no encontrado en este expediente.</p>

  return (
    <FormEnvioSimple
      expediente={expediente.data}
      movimiento={movimiento.data ?? null}
      previos={previos.data?.items ?? []}
    />
  )
}

function FormEnvioSimple({
  expediente,
  movimiento,
  previos,
}: {
  expediente: Expediente
  movimiento: Movimiento | null
  previos: EnvioPuma[]
}) {
  const router = useRouter()
  const qc = useQueryClient()
  const volver = `/expedientes/${expediente.id}`
  const yo = useUsuarioActual().data
  const [archivoFirmado, setArchivoFirmado] = useState<File | null>(null)
  const [adjuntosNuevos, setAdjuntosNuevos] = useState<File[]>([])
  const [errorServidor, setErrorServidor] = useState<string | null>(null)
  const [envioFallido, setEnvioFallido] = useState<EnvioPuma | null>(null)
  const [viendo, setViendo] = useState<EnvioPuma | null>(null)
  const inputFirmado = useRef<HTMLInputElement>(null)
  const inputAdjuntos = useRef<HTMLInputElement>(null)

  const enviado = previos.find((e) => e.estado === "enviado" || e.estado === "pendiente")

  // PDF firmado del escrito del movimiento (solo si el escrito es propio y está finalizado).
  const escrito = movimiento?.escrito
  const firmasEscrito = useQuery<FirmaEscrito[]>({
    queryKey: ["firmas", escrito?.id],
    queryFn: () => firmaApi.firmas(escrito!.id),
    enabled: !!escrito?.propio && escrito.estado === "finalizado",
  })
  const ultimaFirma = firmasEscrito.data?.length
    ? firmasEscrito.data.reduce((a, b) => (b.id > a.id ? b : a))
    : null

  // Adjuntos ya cargados: los del movimiento (si hay) y los del expediente.
  const baseMovimiento = movimiento ? `/movimientos-expediente/${movimiento.id}` : null
  const adjMovimiento = useQuery<Attachment[]>({
    queryKey: ["adjuntos", baseMovimiento],
    queryFn: () => adjuntosApi.listar(baseMovimiento!),
    enabled: !!baseMovimiento,
  })
  const adjExpediente = useQuery<Attachment[]>({
    queryKey: ["adjuntos", `/expedientes/${expediente.id}`],
    queryFn: () => adjuntosApi.listar(`/expedientes/${expediente.id}`),
  })

  const {
    register,
    control,
    handleSubmit,
    setValue,
    getValues,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      organismo: null,
      con_acceso: null,
      id_tipo_movimiento: "",
      descripcion: movimiento?.descripcion ?? "",
      pronto_despacho: false,
      firmantes: [],
      adjuntos_guardados: [],
    },
  })

  // Tipos de escrito: dependen del organismo (como `buscarTipoMovimientos` del Yii).
  const organismoElegido = watch("organismo")
  const tipos = useQuery<TipoMovimientoPuma[]>({
    queryKey: ["puma", "tipos-movimiento", expediente.id_expediente_puma, organismoElegido?.id],
    queryFn: () => tiposMovimiento(expediente.id_expediente_puma, organismoElegido!.id),
    enabled: !!organismoElegido,
    staleTime: 5 * 60_000,
    retry: false,
  })
  // Si cambian el organismo o el rol, el tipo elegido puede dejar de valer.
  const tipoElegido = watch("id_tipo_movimiento")
  useEffect(() => {
    if (tipoElegido && tipos.data && !tipos.data.some((t) => t.id_tipo_movimiento === tipoElegido))
      setValue("id_tipo_movimiento", "")
  }, [tipos.data, tipoElegido, setValue])
  const textoTipos = !organismoElegido
    ? "Elegí primero el organismo"
    : tipos.isFetching
      ? "Cargando tipos…"
      : tipos.isError
        ? "No se pudieron cargar"
        : tipos.data?.length
          ? "Elegí un tipo de escrito"
          : "PUMA no devolvió tipos para ese organismo"

  // Por defecto firma el usuario logueado, si tiene persona de PUMA (como el Yii, que
  // precargaba los firmantes del movimiento).
  useEffect(() => {
    if (!yo?.id_persona_puma || getValues("firmantes").length) return
    setValue("firmantes", [{ id: yo.id_persona_puma, nombre: yo.name }])
  }, [yo, getValues, setValue])

  const bloqueado = !!enviado || isSubmitting
  const sinPersona = !!yo && !yo.id_persona_puma

  const onSubmit = async (v: Form) => {
    setErrorServidor(null)
    setEnvioFallido(null)
    if (!archivoFirmado && !ultimaFirma) {
      setErrorServidor("Subí el archivo firmado digitalmente.")
      return
    }
    if (!confirm("¿Enviar a PUMA? Una vez aceptado, el envío no se puede deshacer.")) return
    try {
      const envio = await enviosPumaApi.ingresoSimple({
        id_expediente: expediente.id,
        id_movimiento: movimiento?.id,
        id_organismo: v.organismo!.id,
        id_organismo_con_acceso: v.con_acceso?.id ?? null,
        id_tipo_movimiento: v.id_tipo_movimiento,
        descripcion: v.descripcion.trim(),
        pronto_despacho: v.pronto_despacho,
        firmantes: v.firmantes.map((f) => f.id),
        archivoFirmado,
        idAdjuntos: v.adjuntos_guardados,
        adjuntosNuevos,
      })
      await qc.invalidateQueries({ queryKey: ["envios-puma"] })
      toast.success(
        envio.id_puma ? `Envío exitoso (movimiento ${envio.id_puma} en PUMA)` : "Envío exitoso",
      )
      router.push(volver)
    } catch (e) {
      setErrorServidor(e instanceof Error ? e.message : "Error")
      // PUMA lo rechazó: el envío igual quedó registrado; se muestra para ver el detalle.
      const idEnvio = e instanceof ApiError ? e.headers?.get(HEADER_ENVIO_PUMA) : null
      qc.invalidateQueries({ queryKey: ["envios-puma"] })
      if (idEnvio) enviosPumaApi.obtener(idEnvio).then(setEnvioFallido, () => {})
    }
  }

  const adjuntosGuardados = [
    ...(adjMovimiento.data ?? []).map((a) => ({ ...a, origen: "Movimiento" })),
    ...(adjExpediente.data ?? []).map((a) => ({ ...a, origen: "Expediente" })),
  ]

  return (
    <article className="space-y-6">
      <header>
        <Link href={volver} className="text-sm text-brand-600 hover:underline">
          ← Volver al expediente
        </Link>
        <h1 className="mt-3 text-2xl font-bold tracking-tight">Envío simple a PUMA</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Efectuará un envío a PUMA al expediente{" "}
          <span className="font-medium text-foreground">
            {expediente.numero_expediente ?? expediente.id_expediente_puma}
          </span>
          {expediente.caratula && <> · {expediente.caratula}</>}
        </p>
        {movimiento && (
          <p className="mt-1 text-sm text-muted-foreground">
            Movimiento: <span className="text-foreground">{movimiento.descripcion}</span>
          </p>
        )}
      </header>

      {sinPersona && (
        <Aviso tipo="advertencia">
          Tu usuario no tiene una persona de PUMA asociada: un administrador tiene que asignártela
          para poder enviar.
        </Aviso>
      )}
      {enviado && (
        <Aviso tipo="error">
          Envío a PUMA ya realizado el {formatDateTime(enviado.created_at)}{" "}
          <EstadoEnvioBadge estado={enviado.estado} />{" "}
          <button type="button" className="underline" onClick={() => setViendo(enviado)}>
            Ver detalle
          </button>
        </Aviso>
      )}
       {errorServidor && (
            <Aviso tipo="error">
              <p>{errorServidor}</p>
              {envioFallido && (
                <button
                  type="button"
                  className="mt-1 text-xs underline"
                  onClick={() => setViendo(envioFallido)}
                >
                  El intento quedó registrado: ver el detalle
                </button>
              )}
            </Aviso>
          )}

      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-6 lg:grid-cols-2">
       
        <div className="space-y-6">
          <Grupo titulo="Archivo firmado digitalmente">
            {ultimaFirma && !archivoFirmado && (
              <div className="flex items-start gap-3 rounded-md border bg-emerald-50/60 p-3 text-sm">
                <FileCheck2 className="mt-0.5 size-4 shrink-0 text-emerald-700" />
                <div>
                  <p className="font-medium">
                    Se envía el PDF firmado del escrito {escrito?.referencia}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Última firma: {ultimaFirma.certificado_cn ?? "—"} ·{" "}
                    {formatDateTime(ultimaFirma.created_at)}. Si subís otro archivo, se usa ese.
                  </p>
                </div>
              </div>
            )}
            <input
              ref={inputFirmado}
              type="file"
              accept="application/pdf,.pdf"
              disabled={bloqueado}
              onChange={(e) => setArchivoFirmado(e.target.files?.[0] ?? null)}
              className={claseArchivo}
            />
            {archivoFirmado && (
              <ArchivoElegido
                archivo={archivoFirmado}
                onQuitar={() => {
                  setArchivoFirmado(null)
                  if (inputFirmado.current) inputFirmado.current.value = ""
                }}
              />
            )}
            {!ultimaFirma && escrito && !escrito.propio && (
              <p className="text-xs text-muted-foreground">
                El escrito del movimiento es de otro usuario: subí el PDF firmado.
              </p>
            )}

            <div className="pt-2">
              <Label htmlFor="firmantes">Firmante(s)</Label>
              <Controller
                control={control}
                name="firmantes"
                render={({ field }) => (
                  <SelectEmpleados
                    id="firmantes"
                    value={field.value}
                    onChange={field.onChange}
                    disabled={bloqueado}
                  />
                )}
              />
              <FieldError>{errors.firmantes?.message}</FieldError>
            </div>
          </Grupo>

          <Grupo titulo="Adjuntos">
            {adjuntosGuardados.length > 0 && (
              <Controller
                control={control}
                name="adjuntos_guardados"
                render={({ field }) => (
                  <ul className="divide-y rounded-md border">
                    {adjuntosGuardados.map((a) => (
                      <li key={a.id}>
                        <label className="flex cursor-pointer items-center gap-3 p-2 text-sm hover:bg-accent/50">
                          <input
                            type="checkbox"
                            disabled={bloqueado}
                            checked={field.value.includes(a.id)}
                            onChange={(e) =>
                              field.onChange(
                                e.target.checked
                                  ? [...field.value, a.id]
                                  : field.value.filter((x) => x !== a.id),
                              )
                            }
                          />
                          <Paperclip className="size-4 text-muted-foreground" />
                          <span className="flex-1 truncate">{a.filename}</span>
                          <Badge variant="neutro">{a.origen}</Badge>
                          <span className="text-xs text-muted-foreground">
                            {formatBytes(a.size)}
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )}
              />
            )}
            <input
              ref={inputAdjuntos}
              type="file"
              multiple
              accept={ACCEPT_ADJUNTOS}
              disabled={bloqueado}
              onChange={(e) => {
                const nuevos = Array.from(e.target.files ?? [])
                setAdjuntosNuevos((prev) => [...prev, ...nuevos])
                e.target.value = ""
              }}
              className={claseArchivo}
            />
            {adjuntosNuevos.map((a, i) => (
              <ArchivoElegido
                key={`${a.name}-${i}`}
                archivo={a}
                onQuitar={() => setAdjuntosNuevos((prev) => prev.filter((_, j) => j !== i))}
              />
            ))}
          </Grupo>
        </div>

        <div className="space-y-6">
          <Grupo titulo="Datos del escrito">
            <div>
              <Label htmlFor="organismo">Organismo</Label>
              <Controller
                control={control}
                name="organismo"
                render={({ field }) => (
                  <SelectOrganismoHabilitado
                    id="organismo"
                    idExpedientePuma={expediente.id_expediente_puma}
                    value={field.value}
                    onChange={field.onChange}
                    disabled={bloqueado}
                  />
                )}
              />
              <FieldError>{errors.organismo?.message}</FieldError>
            </div>
            <div>
              <Label htmlFor="con_acceso">Organismo con acceso</Label>
              <Controller
                control={control}
                name="con_acceso"
                render={({ field }) => (
                  <SelectOrganismo
                    id="con_acceso"
                    value={field.value}
                    onChange={field.onChange}
                    placeholder={
                      expediente.id_secretaria
                        ? "La secretaría del expediente"
                        : "Buscá el organismo…"
                    }
                    disabled={bloqueado}
                  />
                )}
              />
              {!expediente.id_secretaria && (
                <p className="mt-1 text-xs text-muted-foreground">
                  El expediente no tiene secretaría: elegí el organismo con acceso.
                </p>
              )}
            </div>
            <div>
              <div>
                <Label htmlFor="id_tipo_movimiento">Tipo de escrito</Label>
                <Select
                  id="id_tipo_movimiento"
                  disabled={bloqueado || !tipos.data?.length}
                  {...register("id_tipo_movimiento")}
                >
                  <option value="">{textoTipos}</option>
                  {tipos.data?.map((t) => (
                    <option key={t.id_tipo_movimiento} value={t.id_tipo_movimiento}>
                      {t.descripcion}
                    </option>
                  ))}
                </Select>
                <FieldError>
                  {errors.id_tipo_movimiento?.message ??
                    (tipos.isError && tipos.error instanceof Error ? tipos.error.message : null)}
                </FieldError>
              </div>
            </div>
            <div>
              <Label htmlFor="descripcion">Descripción</Label>
              <Textarea
                id="descripcion"
                rows={3}
                disabled={bloqueado}
                placeholder={movimiento ? "Si queda vacía, la del movimiento" : undefined}
                {...register("descripcion")}
              />
              <FieldError>{errors.descripcion?.message}</FieldError>
            </div>
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input type="checkbox" disabled={bloqueado} {...register("pronto_despacho")} />
              Pronto despacho
            </label>
          </Grupo>

          

          <div className="flex justify-end gap-2">
            <Button asChild variant="outline">
              <Link href={volver}>Cancelar</Link>
            </Button>
            <Button type="submit" disabled={bloqueado || sinPersona}>
              {isSubmitting ? <Loader2 className="animate-spin" /> : <Send />}
              {isSubmitting ? "Enviando a PUMA…" : "Enviar a PUMA"}
            </Button>
          </div>
        </div>
      </form>

      <EnvioPumaDialog envio={viendo} onCerrar={() => setViendo(null)} />
    </article>
  )
}

function Grupo({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <fieldset className="space-y-4 rounded-xl border bg-card p-5 shadow-suave">
      <legend className="px-1 text-sm font-semibold text-primary">{titulo}</legend>
      {children}
    </fieldset>
  )
}

function Aviso({ tipo, children }: { tipo: "error" | "advertencia"; children: React.ReactNode }) {
  const clases =
    tipo === "error"
      ? "border-destructive/30 bg-destructive/5 text-destructive"
      : "border-amber-200 bg-amber-50 text-amber-800"
  const Icono = tipo === "error" ? AlertTriangle : Info
  return (
    <div className={`flex items-start gap-2 rounded-md border p-3 text-sm ${clases}`}>
      <Icono className="mt-0.5 size-4 shrink-0" />
      <div>{children}</div>
    </div>
  )
}

function ArchivoElegido({ archivo, onQuitar }: { archivo: File; onQuitar: () => void }) {
  return (
    <div className="flex items-center gap-2 rounded-md border px-3 py-1.5 text-sm">
      <span className="flex-1 truncate">{archivo.name}</span>
      <span className="text-xs text-muted-foreground">{formatBytes(archivo.size)}</span>
      <button
        type="button"
        title="Quitar"
        onClick={onQuitar}
        className="text-muted-foreground hover:text-destructive"
      >
        <X className="size-4" />
      </button>
    </div>
  )
}
