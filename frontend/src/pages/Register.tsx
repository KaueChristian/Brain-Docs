import { Button } from "@/components/ui/button"
import { Link } from "react-router-dom"

export const RegisterPage = () => {
    return (
        <div className="h-screen w-fit m-auto flex flex-col items-stretch justify-center gap-4">
            <Link to="/app">
                <Button>App</Button>
            </Link>
            <Link to="/login">
                <Button variant="secondary">Login</Button>
            </Link>
        </div>
    )
}