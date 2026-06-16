import { createContext, useContext, type Dispatch, type SetStateAction } from "react";

interface AuthContextType {
  isLogged: boolean;
  setIsLogged: Dispatch<SetStateAction<boolean>>;
}

export const AuthContext = createContext<AuthContextType>({
  isLogged: false,
  setIsLogged: () => {}, 
});

export const useAuth = () => useContext(AuthContext);