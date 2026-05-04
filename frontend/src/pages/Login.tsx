import { Button } from "@/components/ui/button"
import { CheckCircle2, File, Info } from "lucide-react"
import logo from "@/assets/logo_lineart_white.png"
import { Input } from "@/components/ui/input"

export const LoginPage = () => {
    
    
    return (
        <form>
            <div className="bg-slate-900 text-stone-100 p-3 border-b-2 border-slate-900 flex justify-between items-center">
                <span className="font-bold tracking-widest uppercase text-xs flex items-center gap-2">
                    <div className="w-2 h-2 bg-emerald-500 rounded-none animate-pulse"></div>
                    fazer login
                    </span>
                <span className="flex items-center gap-4">
                    <p className="text-xl font-black uppercase">Brain-Docs</p>
                    <img src={logo} alt="" className="h-10"/>
                </span>
            </div>

            <Input
                type="text"
                placeholder="Insira seu e-mail..."
            />

            <Input
                type="password"
                placeholder="Insira sua senha..."
            />

            <label htmlFor="keep-logged" className="flex items-center w-fit g-2">
                <Input id="keep-logged" type="checkbox" className="h-4 w-4"/>
                <p className="w-fit underline">Manter logado</p>
            </label>
        </form>
    )
}