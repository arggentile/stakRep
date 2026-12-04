"use client"

import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { useForm } from "react-hook-form"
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

const schema = z
  .object({
    id_estado: z.string().min(1, "Elegí un estado"),
    fecha: z.string().min(1, "Elegí la fecha"),
    descripcion: z.string().trim().min(1, "Requerido").max(2000, "Máximo 2000 caracteres"),
    con_escrito: z.boolean(),
    tipo: z.string(),
    asunto: z.string().trim().max(100, "Máximo 100 caracteres"),
    destinatario: z.string().trim().max(100, "Máximo 100 caracteres"),
  })
  .superRefine((v, ctx) => {
    if (!v.con_escrito) return
    if (!v.tipo) ctx.addIssue({ code: "custom", path: ["tipo"], message: "Elegí un tipo" })
    if (!v.asunto) ctx.addIssue({ code: "custom", path: ["asunto"], message: "Requerido" })
    if (!v.destinatario)
      ctx.addIssue({ code: "custom", path: ["destinatario"], message: "Requerido" })
  })

type Form = z.infer<typeof schema>

/** "2026-12-04T10:30" en hora local, para el valor inicial de un <input type="datetime-local">. */
function ahoraLocal(): string {
  const d = new Date()
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

interface Props {
  expedienteId: number
  abierto: boolean
  onAbiertoChange: (v: boolean) => void
  /** Si viene, el diálogo solo agrega un escrito a este movimiento (que no tiene). */
  movimiento?: Movimiento | null
}

/**
 * Alta de un movimiento del expediente, con la opción de redactar un escrito vinculado.
 * Con `movimiento`, sirve para agregarle el escrito a uno existente.
 *
 * Si hay escrito, al terminar se abre el editor ONLYOFFICE, que vuelve a este expediente.
 */
export function MovimientoDialog({ expedienteId, abierto, onAbiertoChange, movimiento }: Props) {
  const router = useRouter()
  const qc = useQueryClient()
  const soloEscrito = !!movimiento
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
    handleSubmit,
    watch,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      id_estado: "",
      fecha: ahoraLocal(),
      descripcion: "",
      con_escrito: false,
      tipo: "nota",
      asunto: "",
      destinatario: "",
    },
  })

  // Cada vez que se abre, arranca limpio. En modo "solo escrito" los datos del movimiento ya
  // existen: se completan para que pase la validación y el bloque del escrito queda activo.
  useEffect(() => {
    if (!abierto) return
    setArchivo(null)
    setErrorServidor(null)
    reset({
      id_estado: movimiento?.id_estado ?? "",
      fecha: ahoraLocal(),
      descripcion: movimiento?.descripcion ?? "",
      con_escrito: soloEscrito,
      tipo: "nota",
      asunto: "",
      destinatario: "",
    })
  }, [abierto, movimiento, soloEscrito, reset])

  const conEscrito = watch("con_escrito")
  const volver = `/expedientes/${expedienteId}`

  const onSubmit = async (v: Form) => {
    setErrorServidor(null)
    const escrito = {
      tipo: v.tipo,
      asunto: v.asunto.trim(),
      destinatario: v.destinatario.trim(),
      archivo: archivo ?? undefined,
    }
    try {
      let resultado: Movimiento
      if (movimiento) {
        resultado = await movimientosApi.agregarEscrito(movimiento.id, escrito)
      } else {
        const datos = {
          id_expediente: expedienteId,
          id_estado: v.id_estado,
          descripcion: v.descripcion.trim(),
          // datetime-local no tiene zona: se interpreta en la hora local del navegador.
          fecha_creacion: new Date(v.fecha).toISOString(),
        }
        resultado = v.con_escrito
          ? await movimientosApi.crearConEscrito(datos, escrito)
          : await movimientosApi.crear(datos)
      }

      await Promise.all([
        qc.invalidateQueries({ queryKey: ["movimientos", expedienteId] }),
        resultado.escrito && qc.invalidateQueries({ queryKey: ["escritos"] }),
      ])
      onAbiertoChange(false)

      if (resultado.escrito) {
        toast.success(`Se creó el escrito ${resultado.escrito.referencia}. Abriendo el editor…`)
        router.push(rutaRedactar(resultado.escrito.id, volver))
      } else {
        toast.success("Movimiento registrado")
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
          <DialogTitle>{soloEscrito ? "Agregar escrito al movimiento" : "Nuevo movimiento"}</DialogTitle>
          <DialogDescription>
            {soloEscrito
              ? `Se crea un escrito en borrador para «${movimiento?.descripcion}» y se abre el editor.`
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
                  <Label htmlFor="descripcion">Descripción</Label>
                  <Textarea
                    id="descripcion"
                    rows={3}
                    placeholder="Ej.: Se presenta escrito solicitando informes"
                    {...register("descripcion")}
                  />
                  <FieldError>{errors.descripcion?.message}</FieldError>
                </div>

                <label className="flex cursor-pointer items-start gap-3 rounded-md border p-3 hover:bg-accent/50">
                  <input type="checkbox" className="mt-1" {...register("con_escrito")} />
                  <div>
                    <p className="text-sm font-medium">Redactar un escrito para este movimiento</p>
                    <p className="text-xs text-muted-foreground">
                      Se crea en borrador y se abre el editor. Al guardar, volvés a este expediente.
                    </p>
                  </div>
                </label>
              </>
            )}

            {conEscrito && (
              <fieldset className="space-y-4 rounded-md border bg-muted/30 p-4 animate-in fade-in-0">
                <legend className="px-1 text-sm font-semibold">Escrito</legend>
                <div className="grid gap-4 sm:grid-cols-3">
                  <div>
                    <Label htmlFor="tipo">Tipo</Label>
                    <Select id="tipo" {...register("tipo")}>
                      {tipos?.map((t) => (
                        <option key={t.tipo} value={t.tipo}>
                          {t.nombre}
                        </option>
                      ))}
                    </Select>
                    <FieldError>{errors.tipo?.message}</FieldError>
                  </div>
                  <div className="sm:col-span-2">
                    <Label htmlFor="destinatario">Destinatario</Label>
                    <Input id="destinatario" {...register("destinatario")} />
                    <FieldError>{errors.destinatario?.message}</FieldError>
                  </div>
                </div>
                <div>
                  <Label htmlFor="asunto">Asunto</Label>
                  <Input id="asunto" {...register("asunto")} />
                  <FieldError>{errors.asunto?.message}</FieldError>
                </div>
                <div>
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
              </fieldset>
            )}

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
                  : "Registrar movimiento"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
