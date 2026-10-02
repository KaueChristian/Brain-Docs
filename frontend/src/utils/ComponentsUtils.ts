/**
 * `cn` vem do pacote oficial `cn` (shadcn + aidenybai), o mesmo que o CLI do
 * shadcn passou a importar nos componentes gerados (`import { cn } from "cn"`).
 * Substitui `clsx` + `tailwind-merge` com a mesma API.
 *
 * Este arquivo só existe porque `components.json` aponta o alias `utils` para
 * cá; os componentes importam direto de "cn".
 */
export { cn } from "cn";
