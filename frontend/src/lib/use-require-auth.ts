"use client"

import { useEffect } from "react"
import { useRouter } from "next/navigation"
import { useAuth } from "@/stores/auth"

/** Hidrata el token y redirige a /login si no hay sesión. Devuelve el token actual. */
export function useRequireAuth(): string | null {
  const router = useRouter()
  const { token, hydrate } = useAuth()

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

  return token
}
