import { createHashRouter, Navigate, RouterProvider } from "react-router-dom";

import { AppLayout } from "./layouts/AppLayout";
import { AppPage } from "./pages/App";

const router = createHashRouter([
  {
    path: "/",
    element: <Navigate to="/app" replace />,
  },
  {
    path: "/app",
    element: <AppLayout />,
    children: [
      {
        // Auditoria é a pasta; conversa é cada histórico dentro dela. Sem
        // `conversa`, a tela abre uma conversa nova sobre o mesmo acervo.
        path: ":audit?/:conversa?",
        element: <AppPage />,
      },

      // TODO: IMPLEMENT LATER
      // { path: "settings", element: <SettingsPage /> },
      // { path: "user", element: <UserDataPage /> },
      // { path: "help", element: <HelpPage /> },
    ],
  },
]);

export const AppRouter = () => {
  return <RouterProvider router={router} />;
};
