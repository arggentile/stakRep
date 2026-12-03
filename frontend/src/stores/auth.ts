"use client"

import { create } from "zustand"

interface AuthState {
  token: string | null
  setToken: (t: string | null) => void
  logout: () => void
  hydrate: () => void
}

export const useAuth = create<AuthState>((set) => ({
  token: null,
  setToken: (t) => {
    if (typeof window !== "undefined") {
      if (t) localStorage.setItem("token", t)
      else localStorage.removeItem("token")
    }
    set({ token: t })
  },
  logout: () => {
    if (typeof window !== "undefined") localStorage.removeItem("token")
    set({ token: null })
  },
  hydrate: () => {
    if (typeof window === "undefined") return
    const t = localStorage.getItem("token")
    if (t) set({ token: t })
  },
}))
