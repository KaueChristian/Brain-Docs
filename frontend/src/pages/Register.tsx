
import logo from "@/assets/logo_lineart_white.png";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/AuthHook";
import { CheckCircle2, Eye, EyeClosed, Loader2 } from "lucide-react";
import { useState, type SubmitEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

export const RegisterPage = () => {

  const { setIsLogged } = useAuth();
  const navigate = useNavigate();

  const [ showPassword, setShowPassword ] = useState(false);
  const [ errorMsg, setErrorMsg ] = useState<string>();
  
  const [ isWaiting, setIsWaiting ] = useState(false);
  
  const onSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrorMsg(undefined);

    const formData = new FormData(e.currentTarget);
    const { email, password, confirm } =
      Object.fromEntries(formData);

    if (!email || !password || !confirm) {
      setErrorMsg("É necessário preencher todos os campos!");
      return;
    }

    if (password !== confirm) {
      setErrorMsg("As senhas precisam ser iguais");
      return;
    }

    try {
      setIsWaiting(true);

      const response = await fetch("http://localhost:8000/users/", {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            email,
            password,
          }),
        }
      );

      if (!response.ok) {
        const data = await response.json();
        setErrorMsg(data.msg || "Erro ao criar conta.");
        return;
      }

      setIsLogged(true);
      navigate("/app");
    } catch (err) {
      console.error(err);
      setErrorMsg("Erro ao conectar com o servidor.");
    } finally {
      setIsWaiting(false);
    }
  }
  
  return (
      <div className="h-full">
          <form className="w-fit border-2 border-black bg-white" onSubmit={onSubmit}>
              <div className="bg-slate-900 text-stone-100 p-3 border-b-2 border-slate-900 flex justify-between items-center gap-10 w-full">
                  <span className="font-bold tracking-widest uppercase text-xs flex items-center gap-2 text-nowrap">
                      <div className="w-2 h-2 bg-emerald-500 rounded-none animate-pulse"></div>
                      fazer registro
                      </span>
                  <span className="flex items-center gap-4 w-fit">
                      <p className="text-xl font-black uppercase text-nowrap">Brain-Docs</p>
                      <img src={logo} alt="" className="h-10"/>
                  </span>
              </div>

              <div className="p-8 flex flex-col gap-4">
                <Input
                  className="w-md"
                  type="text"
                  name="email"
                  placeholder="Insira seu e-mail..."
                />

                <div className="relative">
                  <Input
                    className="w-md"
                    type={showPassword ? "text" : "password"}
                    name="password"
                    placeholder="Insira sua senha..."
                  />
                  <button 
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="cursor-pointer w-fit h-fit p-1 absolute top-1/2 -translate-1/2 right-1 hover:text-emerald-400"
                  >
                      {showPassword ? <EyeClosed className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>

                <div className="relative">
                  <Input
                    className="w-md"
                    type={showPassword ? "text" : "password"}
                    name="confirm"
                    placeholder="Confirme sua senha..."
                  />
                  <button 
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="cursor-pointer w-fit h-fit p-1 absolute top-1/2 -translate-1/2 right-1 hover:text-emerald-400"
                  >
                      {showPassword ? <EyeClosed className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>

                <div className="h-4 flex items-center justify-center -mb-5 max-sm:-mb-2 max-sm:-mt-1">
                  {errorMsg &&
                    <p className="text-sm text-red-500 animate-pulse">
                      {errorMsg}
                    </p>
                  }
                </div>

              </div>
              <div className="w-full border-t-2 border-black bg-stone-200 flex flex-col items-center gap-2 p-4">
                <Button
                  className="w-fit flex"
                  type="submit"
                  disabled={isWaiting}
                >
                  { isWaiting ?
                   <Loader2 className="h-4 w-4 text-emerald-400 animate-spin" strokeWidth={4}/>
                   :
                   <CheckCircle2 className="h-4 w-4 text-emerald-400" strokeWidth={4}/>
                  }
                  Cadastrar
                </Button>
                <div className="flex gap-1">
                  <span className="font-light">Já possui conta?</span>
                  <Link to="/account/login" className="font-bold text-emerald-400 underline">
                    Clique aqui!
                  </Link>
                </div>
              </div>
          </form>
      </div>
  )
}