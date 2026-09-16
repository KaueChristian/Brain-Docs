import { SideBar } from "@/features/SideBar";
import { Outlet } from "react-router-dom";

export const AppLayout = () => {
  return (
    <div className="h-screen w-full flex items-center justify-center bg-neutral-300">
      <SideBar />
      <div className="flex-1 h-full">
        <Outlet />
      </div>
    </div>
  );
};
