import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const buttonVariants = cva(
  `group/button inline-flex shrink-0 w-full h-fit items-center justify-center gap-2 whitespace-nowrap font-bold
  uppercase tracking-wider transition-all select-none outline-none disabled:pointer-events-none disabled:opacity-70
  shadow-(--shadow-brutal-sm) cursor-pointer active:translate-y-1 active:shadow-none disabled:shadow-none`,

  {
    variants: {
      variant: {
        primary:
          "bg-slate-900 text-stone-100 border-2 border-slate-900 hover:bg-slate-800",
          
        secondary:
          "bg-emerald-500 text-stone-100 border-2 border-slate-900 hover:bg-emerald-600",
          
        tertiary:
          "bg-slate-100 text-black border-2 border-slate-900 hover:bg-slate-200",
          
          destructive:
          "bg-red-800 text-stone-100 border-2 border-slate-900 hover:bg-red-700",
      },

      size: {
        default: "py-4 px-4 text-xs",
        sm: "py-2 px-3 text-xs",
        lg: "py-5 px-6 text-sm",
        icon: "p-2",
      },
    },

    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "primary",
  size = "default",
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
