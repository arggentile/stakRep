"use client"

import { useState } from "react"
import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { Button } from "@/components/ui/button"
import { FieldError, Input, Label } from "@/components/ui/input"
import { UUID_V4, type ExpedienteInput } from "@/lib/expedientes"
import { SelectUsuario, usuarioDeSelect } from "@/components/expedientes/select-usuario"

const schema = z.object({
  id_expediente_puma: z
    .string()
    .trim()
    .min(1, "Requerido")
    .regex(UUID_V4, "Tiene que ser un UUID versión 4 (ej. 3f2b8c1e-…-4…)"),
  /** id del usuario como string; "" = sin asignar. */
  id_persona_asignada: z.string(),
})

type Form = z.infer<typeof schema>

export function ExpedienteForm({
  defaultValues,
  submitLabel,
  submittingLabel,
  onSubmit,
  onCancel,
}: {
  defaultValues?: Partial<Form>
  submitLabel: string
  submittingLabel: string
  onSubmit: (data: ExpedienteInput) => Promise<void>
  onCancel: () => void
}) {
  const [serverError, setServerError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: { id_persona_asignada: "", ...defaultValues },
  })

  const submit = async (data: Form) => {
    setServerError(null)
    try {
      await onSubmit({
        id_expediente_puma: data.id_expediente_puma.toLowerCase(),
        id_persona_asignada: usuarioDeSelect(data.id_persona_asignada),
      })
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Error")
    }
  }

  return (
    <form
      onSubmit={handleSubmit(submit)}
      className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <div>
        <Label htmlFor="id_expediente_puma">ID de expediente en PUMA</Label>
        <div className="flex gap-2">
          <Input
            id="id_expediente_puma"
            className="font-mono"
            placeholder="xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx"
            autoComplete="off"
            spellCheck={false}
            {...register("id_expediente_puma")}
          />
          <Button
            type="button"
            variant="secondary"
            className="shrink-0"
            onClick={() =>
              setValue("id_expediente_puma", crypto.randomUUID(), { shouldValidate: true })
            }
          >
            Generar
          </Button>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Pegá el UUID que figura en PUMA, o generá uno nuevo.
        </p>
        <FieldError>{errors.id_expediente_puma?.message}</FieldError>
      </div>

      <div>
        <Label htmlFor="id_persona_asignada">Persona asignada</Label>
        <SelectUsuario id="id_persona_asignada" {...register("id_persona_asignada")} />
        <p className="mt-1 text-xs text-slate-500">Opcional. Se puede cambiar después.</p>
        <FieldError>{errors.id_persona_asignada?.message}</FieldError>
      </div>

      {serverError && (
        <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {serverError}
        </div>
      )}

      <div className="flex gap-3">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? submittingLabel : submitLabel}
        </Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}
