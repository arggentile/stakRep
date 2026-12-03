"use client"

import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useRouter } from "next/navigation"
import Link from "next/link"
import { useState } from "react"
import { apiPost } from "@/lib/api"
import { useAuth } from "@/stores/auth"
import { Button } from "@/components/ui/button"
import { Input, Label, FieldError } from "@/components/ui/input"

const schema = z.object({
  email: z.string().email("Email inválido"),
  password: z.string().min(1, "Requerido"),
})

type Form = z.infer<typeof schema>

export default function LoginPage() {
  const router = useRouter()
  const setToken = useAuth((s) => s.setToken)
  const [serverError, setServerError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Form>({ resolver: zodResolver(schema) })

  const onSubmit = async (data: Form) => {
    setServerError(null)
    try {
      const res = await apiPost<{ access_token: string }>("/auth/login", data)
      setToken(res.access_token)
      router.push("/")
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Error")
    }
  }

  return (
    <div className="mx-auto max-w-sm">
      <h1 className="text-2xl font-bold">Entrar</h1>
      <p className="mt-1 text-sm text-slate-500">
        ¿No tenés cuenta?{" "}
        <Link href="/register" className="text-brand-600 hover:underline">
          Registrate
        </Link>
      </p>

      <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4">
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" {...register("email")} />
          <FieldError>{errors.email?.message}</FieldError>
        </div>
        <div>
          <Label htmlFor="password">Contraseña</Label>
          <Input id="password" type="password" {...register("password")} />
          <FieldError>{errors.password?.message}</FieldError>
        </div>
        {serverError && (
          <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {serverError}
          </div>
        )}
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? "Entrando…" : "Entrar"}
        </Button>
      </form>
    </div>
  )
}
