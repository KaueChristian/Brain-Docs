import * as React from "react"

import { cn } from "@/lib/utils"

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "resize-none field-sizing-content w-full max-h-48 overflow-y-auto border-2 border-slate-900 bg-white p-4 text-sm shadow-(--shadow-brutal-inset) transition-[color,box-shadow] outline-none placeholder:text-muted-foreground focus:shadow-(--shadow-brutal-xs-inset) disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 md:text-sm dark:bg-input/30 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40",
        className
      )}
      {...props}
    />
  )
}

export { Textarea }
