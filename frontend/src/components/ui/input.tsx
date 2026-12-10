import * as React from "react"

import { cn } from "@/lib/utils"
import { Label as LabelPrimitive } from "@/components/ui/label"

const fieldBase =
  "w-full rounded-lg border border-input bg-card px-3 text-base shadow-sm transition-colors " +
  "placeholder:text-muted-foreground focus-visible:border-primary focus-visible:outline-none " +
  "focus-visible:ring-4 focus-visible:ring-ring/15 disabled:cursor-not-allowed disabled:opacity-50 md:text-sm"

const Input = React.forwardRef<HTMLInputElement, React.ComponentProps<"input">>(
  ({ className, type, ...props }, ref) => (
    <input
      type={type}
      className={cn(
        "flex h-9 py-1 file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground",
        fieldBase,
        className,
      )}
      ref={ref}
      {...props}
    />
  ),
)
Input.displayName = "Input"

// Re-exportado acá porque las páginas existentes lo importan de "@/components/ui/input".
export { Textarea } from "@/components/ui/textarea"

/** Select nativo con el estilo de los inputs. */
const Select = React.forwardRef<HTMLSelectElement, React.ComponentProps<"select">>(
  ({ className, children, ...props }, ref) => (
    <select ref={ref} className={cn("flex h-9 py-1", fieldBase, className)} {...props}>
      {children}
    </select>
  ),
)
Select.displayName = "Select"

/** Etiqueta de campo de formulario (bloque, con margen inferior). */
function Label({ className, ...props }: React.ComponentProps<typeof LabelPrimitive>) {
  return <LabelPrimitive className={cn("mb-1.5 block", className)} {...props} />
}

function FieldError({ children }: { children?: React.ReactNode }) {
  if (!children) return null
  return <p className="mt-1 text-sm text-destructive">{children}</p>
}

export { FieldError, Input, Label, Select }
