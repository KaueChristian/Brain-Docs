import "./App.css"
import { AppRouter } from "./routes";
import { AuthContext } from "./hooks/AuthHook";
import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

export default function App() {
  const [isLogged, setIsLogged] = useState(false);
  const [loadingAuth, setLoadingAuth] = useState(true);

  useEffect(() => {
    fetch("http://localhost:8000/users/me", {
      credentials: "include"
    })
      .then((res) => {
        setIsLogged(res.ok);
      })
      .catch(() => {
        setIsLogged(false);
      })
      .finally(() => {
        setLoadingAuth(false);
      });
  }, []);

  if (loadingAuth) {
    return (
      <div className="w-full h-screen grid place-items-center">
        <Loader2 className="h-10 w-10 animate-spin text-emerald-400"/>
      </div>
    );
  }

  return (
    <AuthContext.Provider
      value={{
        isLogged, 
        setIsLogged
      }}
    >
      <AppRouter />
    </AuthContext.Provider>
  );
};