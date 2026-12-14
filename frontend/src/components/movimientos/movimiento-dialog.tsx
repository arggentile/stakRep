"use client"

import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { Controller, useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { FilePlus, Loader2 } from "lucide-react"
import { toast } from "sonner"
import { escritosApi, type TipoEscrito } from "@/lib/escritos"
import {
  movimientosApi,
  rutaRedactar,
  type EstadoMovimiento,
  type Movimiento,
} from "@/lib/movimientos"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { FieldError, Input, Label, Select, Textarea } from "@/components/ui/input"
import { SelectUsuario } from "@/components/expedientes/select-usuario"
import { SelectOrganismo } from "@/components/puma/select-organismo"
import { idDeCatalogo, SelectCatalogo } from "@/components/movimientos/select-catalogo"

const schema = z
  .object({
    id_estado: z.string().min(1, "Elegí un estado"),
    fecha: z.string().min(1, "Elegí la fecha"),
    descripcion: z.string().trim().min(1, "Requerido").max(2000, "Máximo 2000 caracteres"),
    con_escrito: z.boolean(),
    tipo: z.string(),
    asunto: z.string().trim().max(100, "Máximo 100 caracteres"),
    id_destinatario: z.string(),
    secretaria: z.object({ id: z.string(), descripcion: z.string() }).nullable(),
    // Ids de catálogo como string ("" = sin especificar).
    id_objeto_pronunciamiento: z.string(),
    id_tematica: z.string(),
    id_criterio_actuacion: z.string(),
  })
  .superRefine((v, ctx) => {
    // Sin escrito nuevo, tipo/asunto/destinatario son opcionales (datos del movimiento).
    if (!v.con_escrito) return
    if (!v.tipo) ctx.addIssue({ code: "custom", path: ["tipo"], message: "Elegí un tipo" })
    if (!v.asunto) ctx.addIssue({ code: "custom", path: ["asunto"], message: "Requerido" })
    if (!v.id_destinatario)
      ctx.addIssue({ code: "custom", path: ["id_destinatario"], message: "Elegí un destinatario" })
  })

type Form = z.infer<typeof schema>

/** Fecha como valor de un <input type="datetime-local"> ("2026-12-04T10:30"), en hora local. */
function aLocal(d: Date = new Date()): string {
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

/**
 * - `crear`: alta de un movimiento, con la opción de redactar un escrito vinculado.
 * - `editar`: modifica `movimiento` (estado, fecha, descripción, tipo, asunto, destinatario).
 * - `escrito`: crea el escrito de `movimiento`, que todavía no tiene.
 */
export type ModoMovimientoDialog = "crear" | "editar" | "escrito"

interface Props {
  expedienteId: number
  abierto: boolean
  onAbiertoChange: (v: boolean) => void
  modo?: ModoMovimientoDialog
  movimiento?: Movimiento | null
}

function valoresIniciales(modo: ModoMovimientoDialog, m?: Movimiento | null): Form {
  return {
    id_estado: m?.id_estado ?? "",
    fecha: m && modo !== "crear" ? aLocal(new Date(m.fecha_creacion)) : aLocal(),
    descripcion: m?.descripcion ?? "",
    con_escrito: modo === "escrito",
    tipo: m?.tipo_escrito ?? (modo === "editar" ? "" : "nota"),
    asunto: m?.asunto ?? "",
    id_destinatario: m?.id_destinatario != null ? String(m.id_destinatario) : "",
    secretaria:
      m?.id_secretaria && m.secretaria ? { id: m.id_secretaria, descripcion: m.secretaria } : null,
    id_objeto_pronunciamiento: aTexto(m?.id_objeto_pronunciamiento),
    id_tematica: aTexto(m?.id_tematica),
    id_criterio_actuacion: aTexto(m?.id_criterio_actuacion),
  }
}

function aTexto(id: number | null | undefined): string {
  return id != null ? String(id) : ""
}

/**
 * Alta y edición de un movimiento del expediente. Tipo, asunto y destinatario son del
 * movimiento; si además se redacta un escrito, son obligatorios y se usan para crearlo.
 *
 * Si se crea un escrito, al terminar se abre el editor ONLYOFFICE, que vuelve a este expediente.
 */
export function MovimientoDialog({
  expedienteId,
  abierto,
  onAbiertoChange,
  modo = "crear",
  movimiento,
}: Props) {
  const router = useRouter()
  const qc = useQueryClient()
  const soloEscrito = modo === "escrito"
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errorServidor, setErrorServidor] = useState<string | null>(null)

  const { data: estados, isLoading: cargandoEstados } = useQuery<EstadoMovimiento[]>({
    queryKey: ["estados-movimiento"],
    queryFn: () => movimientosApi.estados(),
    enabled: abierto && !soloEscrito,
    staleTime: 5 * 60_000,
  })
  const { data: tipos } = useQuery<TipoEscrito[]>({
    queryKey: ["escritos", "tipos"],
    queryFn: () => escritosApi.tipos(),
    enabled: abierto,
    staleTime: Infinity,
  })

  const {
    register,
    control,
    handleSubmit,
    watch,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: valoresIniciales(modo, movimiento),
  })

  // Cada vez que se abre, arranca con los datos del movimiento (o vacío si es un alta).
  useEffect(() => {
    if (!abierto) return
    setArchivo(null)
    setErrorServidor(null)
    reset(valoresIniciales(modo, movimiento))
  }, [abierto, modo, movimiento, reset])

  const conEscrito = watch("con_escrito")
  const volver = `/expedientes/${expedienteId}`

  const onSubmit = async (v: Form) => {
    setErrorServidor(null)
    const tipo = v.tipo || null
    const asunto = v.asunto.trim() || null
    const idDestinatario = v.id_destinatario ? Number(v.id_destinatario) : null
    const escrito = {
      tipo: v.tipo,
      asunto: v.asunto.trim(),
      id_destinatario: Number(v.id_destinatario),
      archivo: archivo ?? undefined,
    }
    const datos = {
      id_expediente: expedienteId,
      id_estado: v.id_estado,
      descripcion: v.descripcion.trim(),
      // datetime-local no tiene zona: se interpreta en la hora local del navegador.
      fecha_creacion: new Date(v.fecha).toISOString(),
      id_secretaria: v.secretaria?.id ?? null,
      secretaria: v.secretaria?.descripcion ?? null,
      id_objeto_pronunciamiento: idDeCatalogo(v.id_objeto_pronunciamiento),
      id_tematica: idDeCatalogo(v.id_tematica),
      id_criterio_actuacion: idDeCatalogo(v.id_criterio_actuacion),
    }
    try {
      let resultado: Movimiento
      if (modo === "escrito" && movimiento) {
        resultado = await movimientosApi.agregarEscrito(movimiento.id, escrito)
      } else if (modo === "editar" && movimiento) {
        resultado = await movimientosApi.actualizar(movimiento.id, {
          id_estado: datos.id_estado,
          descripcion: datos.descripcion,
          fecha_creacion: datos.fecha_creacion,
          id_secretaria: datos.id_secretaria,
          secretaria: datos.secretaria,
          id_objeto_pronunciamiento: datos.id_objeto_pronunciamiento,
          id_tematica: datos.id_tematica,
          id_criterio_actuacion: datos.id_criterio_actuacion,
          tipo_escrito: tipo,
          asunto,
          id_destinatario: idDestinatario,
        })
      } else if (v.con_escrito) {
        resultado = await movimientosApi.crearConEscrito(datos, escrito)
      } else {
        resultado = await movimientosApi.crear({
          ...datos,
          tipo_escrito: tipo,
          asunto,
          id_destinatario: idDestinatario,
        })
      }

      const escritoNuevo = modo !== "editar" && resultado.escrito
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["movimientos", expedienteId] }),
        qc.invalidateQueries({ queryKey: ["movimientos", "todos"] }),
        escritoNuevo && qc.invalidateQueries({ queryKey: ["escritos"] }),
      ])
      onAbiertoChange(false)

      if (escritoNuevo) {
        toast.success(`Se creó el escrito ${escritoNuevo.referencia}. Abriendo el editor…`)
        router.push(rutaRedactar(escritoNuevo.id, volver))
      } else {
        toast.success(modo === "editar" ? "Movimiento actualizado" : "Movimiento registrado")
      }
    } catch (e) {
      setErrorServidor(e instanceof Error ? e.message : "Error")
    }
  }

  const sinEstados = !soloEscrito && !cargandoEstados && estados?.length === 0

  return (
    <Dialog open={abierto} onOpenChange={(v) => !isSubmitting && onAbiertoChange(v)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {soloEscrito
              ? "Agregar escrito al movimiento"
              : modo === "editar"
                ? "Editar movimiento"
                : "Nuevo movimiento"}
          </DialogTitle>
          <DialogDescription>
            {soloEscrito
              ? `Se crea un escrito en borrador para «${movimiento?.descripcion}» y se abre el editor.`
              : modo === "editar"
                ? "Modificá los datos del movimiento. El escrito vinculado no cambia."
                : "Registrá el movimiento del expediente. Si corresponde, redactá el escrito en el mismo paso."}
          </DialogDescription>
        </DialogHeader>

        {sinEstados ? (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
            No hay estados de movimiento cargados. Un administrador tiene que crearlos antes de
            registrar movimientos.
          </div>
        ) : (
          <form id="form-movimiento" onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            {!soloEscrito && (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <Label htmlFor="id_estado">Estado</Label>
                    <Select id="id_estado" {...register("id_estado")} disabled={cargandoEstados}>
                      <option value="">{cargandoEstados ? "Cargando…" : "Elegí un estado"}</option>
                      {estados?.map((e) => (
                        <option key={e.id} value={e.id}>
                          {e.nombre}
                        </option>
                      ))}
                    </Select>
                    <FieldError>{errors.id_estado?.message}</FieldError>
                  </div>
                  <div>
                    <Label htmlFor="fecha">Fecha del movimiento</Label>
                    <Input id="fecha" type="datetime-local" {...register("fecha")} />
                    <FieldError>{errors.fecha?.message}</FieldError>
                  </div>
                </div>

                <div>
                  <Label htmlFor="secretaria">Secretaría (PUMA)</Label>
                  <Controller
                    control={control}
                    name="secretaria"
                    render={({ field }) => (
                      <SelectOrganismo
                        id="secretaria"
                        value={field.value}
                        onChange={field.onChange}
                      />
                    )}
                  />
                  <FieldError>{errors.secretaria?.message}</FieldError>
                </div>

                <div className="grid gap-4 sm:grid-cols-3">
                  <div>
                    <Label htmlFor="id_objeto_pronunciamiento">Objeto de pronunciamiento</Label>
                    <Controller
                      control={control}
                      name="id_objeto_pronunciamiento"
                      render={({ field }) => (
                        <SelectCatalogo id="id_objeto_pronunciamiento" catalogo="objetos-pronunciamiento" {...field} />
                      )}
                    />
                  </div>
                  <div>
                    <Label htmlFor="id_tematica">Temática</Label>
                    <Controller
                      control={control}
                      name="id_tematica"
                      render={({ field }) => (
                        <SelectCatalogo id="id_tematica" catalogo="tematicas" {...field} />
                      )}
                    />
                  </div>
                  <div>
                    <Label htmlFor="id_criterio_actuacion">Criterio de actuación</Label>
                    <Controller
                      control={control}
                      name="id_criterio_actuacion"
                      render={({ field }) => (
                        <SelectCatalogo id="id_criterio_actuacion" catalogo="criterios-actuacion" {...field} />
                      )}
                    />
                  </div>
                </div>

                <div>
                  <Label htmlFor="descripcion">Descripción</Label>
                  <Textarea
                    id="descripcion"
                    rows={3}
                    placeholder="Ej.: Se presenta escrito solicitando informes"
                    {...register("descripcion")}
                  />
                  <FieldError>{errors.descripcion?.message}</FieldError>
                </div>
              </>
            )}

            <fieldset className="space-y-4 rounded-md border bg-muted/30 p-4">
              <legend className="px-1 text-sm font-semibold">Escrito</legend>
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <Label htmlFor="tipo">Tipo</Label>
                  <Select id="tipo" {...register("tipo")}>
                    {!conEscrito && <option value="">Sin tipo</option>}
                    {tipos?.map((t) => (
                      <option key={t.tipo} value={t.tipo}>
                        {t.nombre}
                      </option>
                    ))}
                  </Select>
                  <FieldError>{errors.tipo?.message}</FieldError>
                </div>
                <div className="sm:col-span-2">
                  <Label htmlFor="id_destinatario">Destinatario</Label>
                  <SelectUsuario
                    id="id_destinatario"
                    textoVacio={conEscrito ? "Elegí un destinatario" : "Sin destinatario"}
                    {...register("id_destinatario")}
                  />
                  <FieldError>{errors.id_destinatario?.message}</FieldError>
                </div>
              </div>
              <div>
                <Label htmlFor="asunto">Asunto</Label>
                <Input id="asunto" {...register("asunto")} />
                <FieldError>{errors.asunto?.message}</FieldError>
              </div>

              {modo === "crear" && (
                <label className="flex cursor-pointer items-start gap-3 rounded-md border bg-background p-3 hover:bg-accent/50">
                  <input type="checkbox" className="mt-1" {...register("con_escrito")} />
                  <div>
                    <p className="text-sm font-medium">Redactar el escrito ahora</p>
                    <p className="text-xs text-muted-foreground">
                      Se crea en borrador y se abre el editor. Al guardar, volvés a este expediente.
                    </p>
                  </div>
                </label>
              )}

              {conEscrito && (
                <div className="animate-in fade-in-0">
                  <Label htmlFor="archivo">Documento existente (opcional)</Label>
                  <input
                    id="archivo"
                    type="file"
                    accept=".docx,.doc,.rtf"
                    onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
                    className="block w-full text-sm text-muted-foreground file:mr-4 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
                  />
                  <p className="mt-1 text-xs text-muted-foreground">
                    Si elegís un archivo, el escrito arranca con su contenido en lugar de la plantilla.
                  </p>
                </div>
              )}
            </fieldset>

            {errorServidor && (
              <div className="rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                {errorServidor}
              </div>
            )}
          </form>
        )}

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => onAbiertoChange(false)}
            disabled={isSubmitting}
          >
            Cancelar
          </Button>
          {!sinEstados && (
            <Button type="submit" form="form-movimiento" disabled={isSubmitting}>
              {isSubmitting ? (
                <Loader2 className="animate-spin" />
              ) : (
                conEscrito && <FilePlus />
              )}
              {isSubmitting
                ? conEscrito
                  ? "Creando el escrito…"
                  : "Guardando…"
                : conEscrito
                  ? "Crear y redactar"
                  : modo === "editar"
                    ? "Guardar cambios"
                    : "Registrar movimiento"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
