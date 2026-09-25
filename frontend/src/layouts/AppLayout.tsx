import { SideBar } from "@/features/SideBar";
import { SidebarProvider } from "@/context/SidebarContext";
import { Outlet } from "react-router-dom";

export const AppLayout = () => {
  return (
    <SidebarProvider>
      <div className="h-screen w-full flex bg-papel text-tinta font-sans overflow-hidden">
        <SideBar />
        <main className="flex-1 min-w-0 h-full">
          <Outlet />
        </main>
      </div>
    </SidebarProvider>
  );
};
