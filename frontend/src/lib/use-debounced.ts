import { useEffect, useState } from "react"

/** Devuelve `valor` recién cuando dejó de cambiar durante `ms` (para buscar en el servidor). */
export function useDebounced<T>(valor: T, ms = 300): T {
  const [demorado, setDemorado] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setDemorado(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return demorado
}
