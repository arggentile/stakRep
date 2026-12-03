"use client"

import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { escritosApi, type TipoEscrito } from "@/lib/escritos"
import { Button } from "@/components/ui/button"
import { Input, Label, FieldError } from "@/components/ui/input"

const schema = z.object({
  tipo: z.string().min(1, "Elegí un tipo"),
  asunto: z.string().min(1, "Requerido").max(100),
  destinatario: z.string().min(1, "Requerido").max(100),
})

type Form = z.infer<typeof schema>

export default function NuevoEscritoPage() {
  const router = useRouter()
  const sp = useSearchParams()
  const postId = sp.get("post_id") ? Number(sp.get("post_id")) : undefined
  const [serverError, setServerError] = useState<string | null>(null)
  const [archivo, setArchivo] = useState<File | null>(null)

  const { data: tipos } = useQuery<TipoEscrito[]>({
    queryKey: ["escritos", "tipos"],
    queryFn: () => escritosApi.tipos(),
  })

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<Form>({ resolver: zodResolver(schema), defaultValues: { tipo: "nota" } })

  const tipoSel = watch("tipo")

  const onSubmit = async (data: Form) => {
    setServerError(null)
    try {
      const esc = await escritosApi.crear({
        ...data,
        postId,
        archivo: archivo ?? undefined,
      })
      router.push(`/escritos/${esc.id}/redactar`)
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Error")
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-2xl font-bold">Redactar escrito</h1>
      <p className="mt-1 text-sm text-slate-500">
        Con estos datos se arma el documento inicial. El texto se redacta en el paso siguiente.
      </p>

      <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-6">
        <div>
          <Label>Tipo de escrito</Label>
          <div className="mt-2 space-y-2">
            {tipos?.map((t) => (
              <label
                key={t.tipo}
                className={
                  "flex cursor-pointer gap-3 rounded-lg border p-3 transition " +
                  (tipoSel === t.tipo
                    ? "border-brand-500 bg-brand-50"
                    : "border-slate-200 hover:border-slate-300")
                }
              >
                <input
                  type="radio"
                  value={t.tipo}
                  {...register("tipo")}
                  className="mt-1"
                />
                <div>
                  <div className="font-medium">{t.nombre}</div>
                  <div className="text-xs text-slate-500">{t.descripcion}</div>
                </div>
              </label>
            ))}
          </div>
          <FieldError>{errors.tipo?.message}</FieldError>
        </div>

        <div>
          <Label htmlFor="asunto">Asunto</Label>
          <Input id="asunto" autoFocus {...register("asunto")} />
          <FieldError>{errors.asunto?.message}</FieldError>
        </div>

        <div>
          <Label htmlFor="destinatario">Destinatario</Label>
          <Input id="destinatario" {...register("destinatario")} />
          <FieldError>{errors.destinatario?.message}</FieldError>
        </div>

        <div>
          <Label htmlFor="archivo">Documento existente (opcional)</Label>
          <input
            id="archivo"
            type="file"
            accept=".docx,.doc,.rtf"
            onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
            className="mt-1 block w-full text-sm text-slate-600 file:mr-4 file:rounded file:border-0 file:bg-brand-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
          />
          <p className="mt-1 text-xs text-slate-500">
            Si elegís un .docx, .doc o .rtf, el escrito arranca con su contenido convertido por
            ONLYOFFICE (en lugar de la plantilla).
          </p>
        </div>

        {serverError && (
          <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {serverError}
          </div>
        )}

        <div className="flex gap-3">
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Creando…" : "Crear y redactar"}
          </Button>
          <Button type="button" variant="secondary" onClick={() => router.back()}>
            Cancelar
          </Button>
        </div>
      </form>
    </div>
  )
}
