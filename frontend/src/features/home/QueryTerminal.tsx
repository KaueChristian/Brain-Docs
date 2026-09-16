import {
  useState,
  useEffect,
  useRef,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { Button } from "@/components/ui/button";
import type { Audit, AuditMessage } from "@/types/audit";
import { File, Minus, Send, TextCursor, Trash } from "lucide-react";
import { auditService } from "@/services/auditService";
import { dirService } from "@/services/dirService";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { fileService } from "@/services/fileService";

export const QueryTerminal = () => {
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const [inputMessage, setInputMessage] = useState("");
  const [isChatting, setIsChatting] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [currentAudit?.contents.length]);

  const handleSubmit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!currentAudit) return;

    const trimmedMessage = inputMessage.trim();

    if (!trimmedMessage || isChatting) return;

    try {
      setIsChatting(true);
      setInputMessage("");

      await (async () => {
        const userMsg: AuditMessage = {
          role: "user",
          content: trimmedMessage,
        };

        currentAudit.contents.push(userMsg);
        await auditService.logContent(currentAudit.meta.id, userMsg);

        const historyPayload: AuditMessage[] = currentAudit.contents.map(
          (m) => ({
            role: m.role === "ai" ? "ai" : "user",
            content: m.content,
          }),
        );

        const res = await fetch("http://localhost:8000/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: trimmedMessage,
            history: historyPayload,
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Erro no chat");

        const aiResponse: AuditMessage = {
          role: "ai",
          content: data.answer,
        };

        await auditService.logContent(currentAudit.meta.id, aiResponse);
        currentAudit.contents.push(aiResponse);
      })();
    } catch (error: unknown) {
      const errorMsg: AuditMessage = {
        role: "error",
        content: (error as Error).message,
      };
      currentAudit.contents.push(errorMsg);
    } finally {
      setIsChatting(false);
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <section className="flex flex-col h-full bg-neutral-100 w-full">
      <header className="flex flex-col p-3 gap-1 border-b border-neutral-300 shrink-0">
        <div className="flex justify-between">
          <h2 className="text-2xl">{currentAudit?.meta.name}</h2>
          <button
            onClick={async () => {
              if (!currentAudit) return;

              const generalDataPath = await dirService.generalDataPath();
              const general = JSON.parse(
                await fileService.read(generalDataPath),
              );

              general.audits = general.audits.filter(
                (a: string) => a != currentAudit.meta.id,
              );
              await fileService.write(generalDataPath, JSON.stringify(general));

              setCurrentAudit(undefined);
              dirService.rmAuditDir(currentAudit?.meta.id);
            }}
            className="
              text-red-900 p-0 bg-red-200 aspect-square grid
              place-items-center rounded cursor-pointer hover:bg-red-300
            "
          >
            <Trash className="h-4" />
          </button>
        </div>

        <div className="flex items-center justify-between gap-4">
          <p className="text-details text-neutral-500">
            Terminal de consulta • llama3.1 • nomic-embed
          </p>

          <div className="rounded-xs text-emerald-500 flex gap-1.5 items-center uppercase text-[10px] w-fit font-mono font-bold">
            <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
            <span>online</span>
          </div>
        </div>
      </header>

      <TerminalTexts
        currentAudit={currentAudit}
        messagesEndRef={messagesEndRef}
      />

      <TerminalInput
        value={inputMessage}
        isChatting={isChatting}
        onChange={setInputMessage}
        onSubmit={handleSubmit}
        onKeyDown={handleKeyDown}
      />
    </section>
  );
};

const TerminalTexts = ({
  currentAudit,
  messagesEndRef,
}: {
  currentAudit?: Audit;
  messagesEndRef: React.RefObject<HTMLDivElement | null>;
}) => {
  return (
    <div className="flex-1 overflow-y-auto p-8">
      <div className="w-full max-w-4xl flex flex-col mx-auto">
        {currentAudit && currentAudit.contents.length > 0 ? (
          <div className="flex flex-col justify-end h-full gap-6">
            {currentAudit.contents.map((msg, idx) => {
              const isAi = msg.role === "ai";
              const isError = msg.role === "error";

              return (
                <div
                  key={`${currentAudit.meta.id}-${idx}`}
                  className={`flex flex-col w-full ${isAi || isError ? "items-start" : "items-end"}`}
                >
                  <span
                    className={`text-details text-[10px] text-${isAi ? "theme" : isError ? "red-500" : "neutral-500"}`}
                  >
                    {isAi ? "ai" : isError ? "erro" : "inspector_401"}
                  </span>

                  <div
                    className={`
                      px-4 py-2.5 rounded border max-w-3xl text-sm leading-relaxed whitespace-pre-wrap
                      ${
                        isAi
                          ? "bg-neutral-50 border-neutral-300"
                          : isError
                            ? "bg-red-200 border-red-500 text-red-900"
                            : "bg-neutral-200 border-neutral-300 text-neutral-900"
                      }
                    `}
                    style={{
                      boxShadow: `${
                        isAi && "16px 0 0 -14px var(--color-theme) inset"
                      }`,
                    }}
                  >
                    {msg.role === "error" && "ERRO: "}
                    {msg.content}
                  </div>
                </div>
              );
            })}

            <div ref={messagesEndRef} className="shrink-0 h-px" />
          </div>
        ) : (
          <div className="w-full h-full my-auto mt-64 flex flex-col gap-3 justify-center items-center text-neutral-400 select-none">
            <div className="flex gap-1.5 items-center opacity-75">
              <File className="w-6 h-6" strokeWidth={1.5} />
              <Minus className="w-4 h-4" strokeWidth={1.5} />
              <TextCursor className="w-6 h-6" strokeWidth={1.5} />
            </div>
            <p className="text-base text-center">
              Envie alguma pergunta ou importe algum arquivo para iniciar a
              auditoria...
            </p>
          </div>
        )}
      </div>
    </div>
  );
};

const TerminalInput = ({
  value,
  isChatting,
  onChange,
  onSubmit,
  onKeyDown,
}: {
  value: string;
  isChatting: boolean;
  onChange: (value: string) => void;
  onSubmit: (e?: FormEvent) => void;
  onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => void;
}) => {
  const isInputEmpty = !value.trim();

  return (
    <div className="border-t p-3 flex flex-col gap-2 bg-neutral-200 border-neutral-300 shrink-0">
      <form
        onSubmit={onSubmit}
        className="flex gap-2 max-w-4xl w-full mx-auto items-center"
      >
        <input
          type="text"
          value={value}
          disabled={isChatting}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Digite sua mensagem..."
          className="rounded-md border px-3 py-2 w-full border-neutral-300 bg-neutral-50 disabled:opacity-50"
        />

        <Button
          type="submit"
          variant="default"
          size="icon"
          disabled={isChatting || isInputEmpty}
        >
          <Send className="w-4 h-4" />
        </Button>
      </form>

      <div className="flex text-[0.7rem] items-center justify-center gap-1 text-subtle">
        <p>
          <kbd className="font-sans px-1 bg-neutral-300 rounded">Enter</kbd>{" "}
          envia
        </p>
        <Minus rotate={90} />
        <p>
          <kbd className="font-sans px-1 bg-neutral-300 rounded">
            Shift + Enter
          </kbd>{" "}
          quebra linha
        </p>
      </div>
    </div>
  );
};
