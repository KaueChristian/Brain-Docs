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
        path: ":audit?",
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
