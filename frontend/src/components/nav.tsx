"use client"

import Link from "next/link"
import { useEffect } from "react"
import { useQuery } from "@tanstack/react-query"
import { useAuth } from "@/stores/auth"
import { apiGet, User } from "@/lib/api"
import { Button } from "@/components/ui/button"

export function Nav() {
  const { token, hydrate, logout } = useAuth()

  useEffect(() => {
    hydrate()
  }, [hydrate])

  const { data: user } = useQuery<User>({
    queryKey: ["me", token],
    queryFn: () => apiGet<User>("/auth/me"),
    enabled: !!token,
    retry: false,
  })

  return (
    <nav className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
        <Link href="/" className="text-lg font-semibold text-brand-600">
          Mini Blog
        </Link>
        <div className="flex items-center gap-3">
          <Link href="/" className="text-sm text-slate-600 hover:text-slate-900">
            Posts
          </Link>
          <Link href="/escritos" className="text-sm text-slate-600 hover:text-slate-900">
            Escritos
          </Link>
          <Link href="/expedientes" className="text-sm text-slate-600 hover:text-slate-900">
            Expedientes
          </Link>
          {token ? (
            <>
              <Link href="/posts/new">
                <Button size="sm">Nuevo post</Button>
              </Link>
              <span className="text-sm text-slate-500">{user?.name}</span>
              <Button variant="ghost" size="sm" onClick={logout}>
                Salir
              </Button>
            </>
          ) : (
            <>
              <Link href="/login" className="text-sm text-slate-600 hover:text-slate-900">
                Entrar
              </Link>
              <Link href="/register">
                <Button size="sm">Registrarse</Button>
              </Link>
            </>
          )}
        </div>
      </div>
    </nav>
  )
}
