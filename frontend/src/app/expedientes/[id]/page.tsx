"use client"

import { Suspense, use, useEffect, useState } from "react"
import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { expedientesApi, type Expediente } from "@/lib/expedientes"
import type { ConsultaPuma } from "@/lib/puma"
import { useRequireAuth } from "@/lib/use-require-auth"
import { formatDateTime } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { toast } from "sonner"
import { SelectUsuario, usuarioDeSelect } from "@/components/expedientes/select-usuario"
import { MovimientosExpediente } from "@/components/movimientos/movimientos-expediente"
import { SeccionAdjuntos } from "@/components/adjuntos/adjuntos"
import { claveDetallePuma, PumaDetalle } from "@/components/expedientes/puma-detalle"
import { PumaMovimientos } from "@/components/expedientes/puma-movimientos"
import { EnviosPumaExpediente } from "@/components/envios-puma/envios-puma"

/** Pestañas de la ficha; se reflejan en `?tab=` para poder linkear a cada una. */
const PESTANIAS = ["resumen", "puma", "movimientos-puma"] as const
type Pestania = (typeof PESTANIAS)[number]

export default function ExpedienteDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  // useSearchParams necesita un Suspense alrededor en Next 15.
  return (
    <Suspense fallback={<p className="text-muted-foreground">Cargando…</p>}>
      <ExpedienteDetalle expedienteId={Number(id)} />
    </Suspense>
  )
}

function ExpedienteDetalle({ expedienteId }: { expedienteId: number }) {
  const token = useRequireAuth()
  const router = useRouter()
  const pathname = usePathname()
  const sp = useSearchParams()
  const qc = useQueryClient()

  const tabParam = sp.get("tab")
  const tab: Pestania = PESTANIAS.includes(tabParam as Pestania)
    ? (tabParam as Pestania)
    : "resumen"
  const cambiarTab = (t: string) => {
    const q = new URLSearchParams(sp)
    if (t === "resumen") q.delete("tab")
    else q.set("tab", t)
    const qs = q.toString()
    router.replace(`${pathname}${qs ? `?${qs}` : ""}`, { scroll: false })
  }

  const { data: exp, isLoading } = useQuery<Expediente>({
    queryKey: ["expediente", expedienteId],
    queryFn: () => expedientesApi.obtener(expedienteId),
    enabled: !!token,
    retry: false,
  })

  // Misma clave que la pestaña "Detalle en PUMA" sin expand: comparten la caché.
  const detallePuma = useQuery<ConsultaPuma>({
    queryKey: claveDetallePuma(expedienteId, []),
    queryFn: () => expedientesApi.detallePuma(expedienteId, []),
    enabled: !!token && !!exp,
    retry: false,
    staleTime: 60_000,
  })
  const enVivo = resumenPuma(detallePuma.data?.datos)
  // Lo que trajo PUMA recién; si no hay (cargando o error), lo último guardado.
  const puma = {
    caratula: enVivo.caratula ?? exp?.caratula ?? null,
    numero: enVivo.numero ?? exp?.numero_expediente ?? null,
    estado: enVivo.estado ?? exp?.estado_expediente ?? null,
    tipoProceso: enVivo.tipoProceso ?? exp?.tipo_proceso ?? null,
    fuero: enVivo.fuero,
  }

  // Al consultar el detalle, el backend guarda estos datos: si cambiaron, el listado queda viejo.
  const desactualizado =
    !!exp &&
    (
      [
        [enVivo.caratula, exp.caratula],
        [enVivo.numero, exp.numero_expediente],
        [enVivo.estado, exp.estado_expediente],
        [enVivo.tipoProceso, exp.tipo_proceso],
      ] as const
    ).some(([vivo, guardado]) => vivo !== null && vivo.trim() !== guardado)
  useEffect(() => {
    if (desactualizado) {
      qc.invalidateQueries({ queryKey: ["expediente", expedienteId], exact: true })
      qc.invalidateQueries({ queryKey: ["expedientes"] })
    }
  }, [desactualizado, expedienteId, qc])

  const borrar = useMutation({
    mutationFn: () => expedientesApi.borrar(expedienteId),
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["expediente", expedienteId] })
      qc.invalidateQueries({ queryKey: ["expedientes"] })
      router.push("/expedientes")
    },
  })

  if (isLoading || !token) return <p className="text-muted-foreground">Cargando…</p>
  if (!exp) return <p className="text-muted-foreground">No encontrado.</p>

  return (
    <article className="space-y-6">
      <header>
        <Link href="/expedientes" className="text-sm text-brand-600 hover:underline">
          ← Volver
        </Link>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="secondary">Expediente #{exp.id}</Badge>
              {puma.numero && <Badge variant="outline">{puma.numero}</Badge>}
              {puma.estado && <Badge variant="outline">{puma.estado}</Badge>}
              {puma.fuero && <Badge variant="outline">{puma.fuero}</Badge>}
            </div>
            <h1 className="mt-2 text-3xl font-bold tracking-tight">
              {puma.caratula ?? "Detalle del expediente"}
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Creado el {formatDateTime(exp.fecha_creacion)}
              {detallePuma.isLoading && " · consultando PUMA…"}
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            <Link href={`/expedientes/${exp.id}/editar`}>
              <Button variant="secondary" size="sm">
                Editar
              </Button>
            </Link>
            <Button
              variant="danger"
              size="sm"
              onClick={() => {
                if (confirm("¿Borrar este expediente? No se puede deshacer.")) borrar.mutate()
              }}
              disabled={borrar.isPending}
            >
              {borrar.isPending ? "Borrando…" : "Borrar"}
            </Button>
          </div>
        </div>
        {borrar.isError && (
          <div className="mt-3 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {borrar.error instanceof Error ? borrar.error.message : "Error"}
          </div>
        )}
      </header>

      <Tabs value={tab} onValueChange={cambiarTab}>
        <TabsList>
          <TabsTrigger value="resumen">Resumen</TabsTrigger>
          <TabsTrigger value="puma">Detalle en PUMA</TabsTrigger>
          <TabsTrigger value="movimientos-puma">Movimientos en PUMA</TabsTrigger>
        </TabsList>

        <TabsContent value="resumen" className="mt-4 space-y-6">
          <Resumen
            exp={exp}
            puma={puma}
            pumaCargando={detallePuma.isLoading}
            pumaError={detallePuma.isError}
          />
          <SeccionAdjuntos
            base={`/expedientes/${exp.id}`}
            descripcion="Documentos del expediente. Los de cada movimiento se ven desde su fila."
          />
          <MovimientosExpediente expedienteId={exp.id} />
          <EnviosPumaExpediente expedienteId={exp.id} />
        </TabsContent>
        <TabsContent value="puma" className="mt-4">
          <PumaDetalle expedienteId={exp.id} />
        </TabsContent>
        <TabsContent value="movimientos-puma" className="mt-4">
          <PumaMovimientos expedienteId={exp.id} />
        </TabsContent>
      </Tabs>
    </article>
  )
}

function Resumen({
  exp,
  puma,
  pumaCargando,
  pumaError,
}: {
  exp: Expediente
  puma: ResumenPuma
  pumaCargando: boolean
  pumaError: boolean
}) {
  const [copiado, setCopiado] = useState(false)
  const copiar = async () => {
    await navigator.clipboard.writeText(exp.id_expediente_puma)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 1500)
  }

  return (
    <>
      <section className="rounded-xl border bg-card p-5 shadow-sm">
        <h2 className="text-sm font-medium text-muted-foreground">ID de expediente en PUMA</h2>
        <div className="mt-2 flex items-center gap-3">
          <code className="flex-1 break-all rounded-md bg-muted px-3 py-2 font-mono text-base">
            {exp.id_expediente_puma}
          </code>
          <Button variant="ghost" size="sm" onClick={copiar}>
            {copiado ? "¡Copiado!" : "Copiar"}
          </Button>
        </div>
      </section>

      <section className="rounded-xl border bg-card p-5 shadow-sm">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-sm font-semibold">Datos en PUMA</h2>
          {pumaCargando ? (
            <p className="text-xs text-muted-foreground">Actualizando desde PUMA…</p>
          ) : pumaError ? (
            <p className="text-xs text-muted-foreground">
              No se pudo consultar PUMA: se muestran los últimos datos guardados.
            </p>
          ) : null}
        </div>
        <dl className="mt-3 grid gap-4 sm:grid-cols-3">
          <DatoPuma titulo="Tipo de proceso" valor={puma.tipoProceso} />
          <DatoPuma titulo="Número de expediente" valor={puma.numero} mono />
          <DatoPuma titulo="Estado de trámite" valor={puma.estado} />
        </dl>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        <PersonaAsignada exp={exp} />
        <Dato titulo="Secretaría (PUMA)" valor={exp.id_secretaria ?? "Sin secretaría"} mono />
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        <Dato titulo="Fecha de creación" valor={formatDateTime(exp.fecha_creacion)} />
        <Dato titulo="Última modificación" valor={formatDateTime(exp.updated_at)} />
      </section>
    </>
  )
}

/** Persona asignada, editable en el lugar: se guarda al elegir otra opción. */
function PersonaAsignada({ exp }: { exp: Expediente }) {
  const qc = useQueryClient()
  const guardar = useMutation({
    mutationFn: (id: number | null) =>
      expedientesApi.actualizar(exp.id, { id_persona_asignada: id }),
    onSuccess: (actualizado) => {
      qc.setQueryData(["expediente", exp.id], actualizado)
      qc.invalidateQueries({ queryKey: ["expedientes"] })
      toast.success(
        actualizado.persona_asignada
          ? `Asignado a ${actualizado.persona_asignada.name}`
          : "Se quitó la persona asignada",
      )
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "No se pudo asignar"),
  })

  return (
    <div className="rounded-xl border bg-card p-5 shadow-sm">
      <label htmlFor="persona-asignada" className="text-sm font-medium text-muted-foreground">
        Persona asignada
      </label>
      <SelectUsuario
        id="persona-asignada"
        className="mt-2"
        value={exp.id_persona_asignada ? String(exp.id_persona_asignada) : ""}
        onChange={(e) => guardar.mutate(usuarioDeSelect(e.target.value))}
        disabled={guardar.isPending}
      />
      {guardar.isPending && <p className="mt-1 text-xs text-muted-foreground">Guardando…</p>}
    </div>
  )
}

function Dato({ titulo, valor, mono }: { titulo: string; valor: string; mono?: boolean }) {
  return (
    <div className="rounded-xl border bg-card p-5 shadow-sm">
      <p className="text-sm font-medium text-muted-foreground">{titulo}</p>
      <p className={mono ? "mt-1 break-all font-mono text-sm" : "mt-1 text-lg font-semibold"}>
        {valor}
      </p>
    </div>
  )
}

function DatoPuma({
  titulo,
  valor,
  mono,
}: {
  titulo: string
  valor: string | null
  mono?: boolean
}) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {titulo}
      </dt>
      <dd className={mono ? "mt-1 font-mono text-base" : "mt-1 text-base font-medium"}>
        {valor ?? <span className="text-muted-foreground">—</span>}
      </dd>
    </div>
  )
}

type ResumenPuma = ReturnType<typeof resumenPuma>

/**
 * Datos del encabezado sacados del detalle de PUMA. La respuesta no tiene schema documentado:
 * se buscan los mismos campos que trae `mis-expedientes` y, si no están, no se muestra nada.
 */
function resumenPuma(respuesta: unknown) {
  const obj = (v: unknown) =>
    typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : null
  const sobre = obj(respuesta)
  const datos = sobre && sobre.success !== false ? (obj(sobre.data) ?? sobre) : null
  const texto = (k: string) => {
    const v = datos?.[k]
    if (typeof v === "string" && v.trim()) return v
    if (typeof v === "number") return String(v)
    const anidado = obj(v)
    for (const n of ["nombre", "descripcion"]) {
      if (typeof anidado?.[n] === "string") return anidado[n] as string
    }
    return null
  }
  return {
    caratula: texto("caratula"),
    numero: texto("numero_expediente"),
    estado: texto("estado_expediente"),
    fuero: texto("fuero"),
    tipoProceso: texto("tipo_proceso"),
  }
}
