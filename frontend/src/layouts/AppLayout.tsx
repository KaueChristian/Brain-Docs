import { Outlet } from "react-router-dom"

export const AppLayout = () => {
  return (
    <div className="p-4 md:p-8 min-h-screen w-full bg-stone-100 flex items-center justify-center">
      <Outlet />
    </div>
  )
}