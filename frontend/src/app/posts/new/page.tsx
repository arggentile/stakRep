"use client"

import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { apiGet, apiPost, Category, PostDetail } from "@/lib/api"
import { useAuth } from "@/stores/auth"
import { Button } from "@/components/ui/button"
import { Input, Label, FieldError, Textarea, Select } from "@/components/ui/input"

const schema = z.object({
  title: z.string().min(1, "Requerido").max(200),
  content: z.string().min(1, "Requerido"),
  category_id: z.coerce.number().int().positive("Elegí una categoría"),
})

type Form = z.infer<typeof schema>

export default function NewPostPage() {
  const router = useRouter()
  const { token, hydrate } = useAuth()
  const [serverError, setServerError] = useState<string | null>(null)

  useEffect(() => {
    hydrate()
  }, [hydrate])

  useEffect(() => {
    if (token === null) {
      // esperá hydrate; si sigue null después, redirect
      const id = setTimeout(() => {
        if (!useAuth.getState().token) router.replace("/login")
      }, 300)
      return () => clearTimeout(id)
    }
  }, [token, router])

  const { data: categories } = useQuery<Category[]>({
    queryKey: ["categories"],
    queryFn: () => apiGet<Category[]>("/categories"),
  })

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Form>({ resolver: zodResolver(schema) })

  const onSubmit = async (data: Form) => {
    setServerError(null)
    try {
      const post = await apiPost<PostDetail>("/posts", data)
      router.push(`/posts/${post.id}`)
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Error")
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-2xl font-bold">Nuevo post</h1>
      <p className="mt-1 text-sm text-slate-500">
        Vas a poder subir archivos adjuntos una vez creado.
      </p>

      <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4">
        <div>
          <Label htmlFor="title">Título</Label>
          <Input id="title" {...register("title")} />
          <FieldError>{errors.title?.message}</FieldError>
        </div>

        <div>
          <Label htmlFor="category_id">Categoría</Label>
          <Select id="category_id" {...register("category_id")} defaultValue="">
            <option value="" disabled>
              Elegí una…
            </option>
            {categories?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
          <FieldError>{errors.category_id?.message}</FieldError>
        </div>

        <div>
          <Label htmlFor="content">Contenido</Label>
          <Textarea id="content" rows={10} {...register("content")} />
          <FieldError>{errors.content?.message}</FieldError>
        </div>

        {serverError && (
          <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {serverError}
          </div>
        )}

        <div className="flex gap-3">
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Creando…" : "Crear post"}
          </Button>
          <Button type="button" variant="secondary" onClick={() => router.back()}>
            Cancelar
          </Button>
        </div>
      </form>
    </div>
  )
}
