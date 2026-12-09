"use client"

import { useQuery } from "@tanstack/react-query"
import { apiGet, type User } from "@/lib/api"
import { useAuth } from "@/stores/auth"

/** Usuario logueado (`/auth/me`). Comparte la caché entre sidebar, búsqueda rápida y páginas. */
export function useUsuarioActual() {
  const token = useAuth((s) => s.token)
  return useQuery<User>({
    queryKey: ["me", token],
    queryFn: () => apiGet<User>("/auth/me"),
    enabled: !!token,
    retry: false,
  })
}
