import { createBrowserRouter, RouterProvider } from "react-router-dom";

import { RegisterPage } from "@/pages/Register"
import { AppLayout } from "./layouts/AppLayout";
import { LoginPage } from "./pages/Login";
import { AppPage } from "./pages/App";

const router = createBrowserRouter([
    {
        path: "",
        element: <AppLayout />,
        children: [
            {
                element: <RegisterPage />,
                index: true
            },
            {
                path: "login",
                element: <LoginPage />,
            },
            {
                path: "app",
                element: <AppPage />,
            }
        ]
    }
]);

export const routerProvider = () => {
  return <RouterProvider router={router} />;
};