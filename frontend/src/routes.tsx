import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";

import { RegisterPage } from "@/pages/Register"
import { AppLayout } from "./layouts/AppLayout";
import { LoginPage } from "./pages/Login";
import { AppPage } from "./pages/App";
import { ProtectedRoute } from "./utils/ProtectedRoute";

const router = createBrowserRouter([
  {
    path: "/account",
    element: <AppLayout />,
    children: [
      { path: "login", element: <LoginPage /> },
      { path: "register", element: <RegisterPage /> },
    ]
  },
  {
    element: <ProtectedRoute />, 
    children: [
      {
        path: "/app",
        element: <AppLayout />,
        children: [
          { index: true, element: <AppPage /> },
        ]
      }
    ]
  },
  {
    path: "/",
    element: <Navigate to="/app" replace />
  },
]);

export const AppRouter = () => {
  return (
    <RouterProvider router={router} />
  );
};