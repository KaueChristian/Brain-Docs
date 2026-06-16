import { useAuth } from "@/hooks/AuthHook";
import { Navigate, Outlet } from "react-router-dom";

export const ProtectedRoute = () => {
  const { isLogged } = useAuth();

  if (!isLogged)
    return <Navigate to="/account/login" replace />;

  return <Outlet />;
};