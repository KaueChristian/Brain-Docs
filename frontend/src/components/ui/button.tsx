import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/utils/ComponentsUtils"

const buttonVariants = cva(
  `
    group/button inline-flex shrink-0 items-center justify-center rounded-lg border border-transparent bg-clip-padding
    text-sm font-medium whitespace-nowrap transition-[background-color,border-color,color,box-shadow,transform]
    duration-150 outline-none select-none active:translate-y-px
    focus-visible:ring-3 focus-visible:ring-theme/30
    disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-erro aria-invalid:ring-3
    aria-invalid:ring-erro/20
    [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4 cursor-pointer
  `,
  {
    variants: {
      variant: {
        default:
          "bg-theme text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.14),0_1px_2px_rgb(7_86_63/0.35)] hover:bg-theme-forte",
        outline:
          "border-fio bg-white text-tinta shadow-[0_1px_0_rgb(22_32_27/0.04)] hover:border-theme/40 hover:bg-theme-soft/50",
        secondary:
          "bg-razao text-tinta hover:bg-razao-2",
        ghost:
          "text-grafite hover:bg-razao-2 hover:text-tinta aria-expanded:bg-razao-2 aria-expanded:text-tinta",
        destructive:
          "bg-erro text-white hover:bg-erro/90 focus-visible:ring-erro/30",
        link: "text-primary underline-offset-4 hover:underline",
        // default: "bg-primary text-primary-foreground hover:bg-primary/80",
        // outline:
        //   "border-border bg-background shadow-xs hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:border-input dark:bg-input/30 dark:hover:bg-input/50",
        // secondary:
        //   "bg-secondary text-secondary-foreground hover:bg-[color-mix(in_oklch,var(--secondary),var(--foreground)_5%)] aria-expanded:bg-secondary aria-expanded:text-secondary-foreground",
        // ghost:
        //   "hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:hover:bg-muted/50",
        // destructive:
        //   "bg-destructive/10 text-destructive hover:bg-destructive/20 focus-visible:border-destructive/40 focus-visible:ring-destructive/20 dark:bg-destructive/20 dark:hover:bg-destructive/30 dark:focus-visible:ring-destructive/40",
        // link: "text-primary underline-offset-4 hover:underline",
      },
      size: {
        default:
          "h-9 gap-1.5 px-2.5 in-data-[slot=button-group]:rounded-md has-data-[icon=inline-end]:pr-2 has-data-[icon=inline-start]:pl-2",
        xs: "h-6 gap-1 rounded-[min(var(--radius-md),8px)] px-2 text-xs in-data-[slot=button-group]:rounded-md has-data-[icon=inline-end]:pr-1.5 has-data-[icon=inline-start]:pl-1.5 [&_svg:not([class*='size-'])]:size-3",
        sm: "h-8 gap-1 rounded-[min(var(--radius-md),10px)] px-2.5 in-data-[slot=button-group]:rounded-md has-data-[icon=inline-end]:pr-1.5 has-data-[icon=inline-start]:pl-1.5",
        lg: "h-10 gap-1.5 px-2.5 has-data-[icon=inline-end]:pr-2 has-data-[icon=inline-start]:pl-2",
        icon: "size-9",
        "icon-xs":
          "size-6 rounded-[min(var(--radius-md),8px)] in-data-[slot=button-group]:rounded-md [&_svg:not([class*='size-'])]:size-3",
        "icon-sm":
          "size-8 rounded-[min(var(--radius-md),10px)] in-data-[slot=button-group]:rounded-md",
        "icon-lg": "size-10",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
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
