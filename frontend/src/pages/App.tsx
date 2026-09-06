import { useState, useRef, useEffect, type ChangeEvent } from 'react';
import { Send, FileText, Loader2, AlertCircle, CheckCircle, Upload, LogOut } from 'lucide-react';
import { type ingestStatus, type message } from "@/types/ingest";
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { formatFileSize, getFileTypeIcon, getPrettyFileType } from '@/utils/file_utils';
import logo from "@/assets/logo_lineart_white.png"
import { useAuth } from '@/hooks/AuthHook';

export const AppPage = () => {  

  const { setIsLogged } = useAuth();

  const [messages, setMessages] = useState<message[]>([]);
  const [input, setInput] = useState('');
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isIngesting, setIsIngesting] = useState(false);
  const [ingestStatus, setIngestStatus] = useState<ingestStatus>();
  const [isChatting, setIsChatting] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      setSelectedFiles(Array.from(e.target.files));
    }
  };

  const handleIngest = async () => {
    setIsIngesting(true);
    setIngestStatus(undefined);
    
    const formData = new FormData();
    
    if (selectedFiles.length > 0) {
      selectedFiles.forEach(file => {
        formData.append('files', file);
      });
    } else {
      throw new Error("Selecione pelo menos um arquivo para fazer upload");
    }
    
    try {
      const res = await fetch('http://localhost:8000/api/ingest', {
        method: 'POST',
        credentials: 'include',
        body: formData
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Erro na ingestão');
      setIngestStatus({ type: 'success', msg: data.message });
      console.log(res)
    } catch (err: unknown) {
      setIngestStatus({ type: 'error', msg: (err as Error).message });
    } finally {
      setIsIngesting(false);
    }
  };

  const handleSendMessage = async (e: React.SubmitEvent) => {
    e.preventDefault();
    if (!input.trim()) return;

    const userMsg = input.trim();
    setMessages(prev => [...prev, { role: 'user', content: userMsg }]);
    setInput('');
    setIsChatting(true);

    try {
      const historyPayload = messages
        .filter(m => !m.isError)
        .map(m => ({
          role: m.role === 'ai' ? 'assistant' : 'user',
          content: m.content
        }));

      const res = await fetch('http://localhost:8000/api/chat', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: userMsg, history: historyPayload })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Erro no chat');
      
      setMessages(prev => [...prev, { role: 'ai', content: data.answer }]);
    } catch (err: unknown) {
      setMessages(prev => [...prev, { role: 'ai', content: `[ERRO DO SISTEMA]: ${(err as Error).message}`, isError: true }]);
    } finally {
      setIsChatting(false);
      inputRef.current?.focus();
    }
  };

  const handleLogout = async () => {
    try {
      await fetch('http://localhost:8000/users/logout', {
        method: 'POST',
        credentials: 'include'
      });
    } catch (err) {
      console.error("Erro ao comunicar com o servidor de autenticação:", err);
    } finally {
      setIsLogged(false);
    }
  };

  return (
    <div className="w-full text-slate-800 font-sans flex justify-center">
      <div className="max-w-6xl w-full flex flex-col md:flex-row gap-6">
        
        {/* Sidebar */}
        <div className="w-full md:w-fit flex flex-col bg-white border-2 border-slate-900 shadow-brutal p-5 rounded-sm">
          <span className='border-b-[3px] border-slate-900 flex items-center gap-2 pb-4'>
            <img src={logo} className="h-10 invert"/>
            <h1 className="text-2xl font-bold uppercase tracking-tight text-slate-900">
              Brain-Docs
            </h1>
          </span>
          <p className="font-mono text-[11px] text-slate-600 uppercase mt-3 font-bold">
            Sistema de Auditoria RAG v2.0
          </p>

          <div className="my-4">
            <input
              id="file-upload-ipt"
              type="file"
              multiple
              className="hidden"
              onChange={handleFileChange}
            />

            <Button
              variant="secondary"
              onClick={() => document.getElementById("file-upload-ipt")?.click()}
            >
              <Upload className="w-4 h-4" />
              Carregar Arquivo
            </Button>
          </div>

          {selectedFiles.length > 0 && (
            <div className="mb-4 bg-stone-200 border-2 border-slate-300 p-4 rounded-sm max-w-full flex flex-col gap-3 max-h-48 overflow-y-auto">
              {selectedFiles.map((selectedFile, idx) => (
                <div key={idx} className="flex flex-col font-mono text-[10px] text-slate-700 leading-relaxed uppercase overflow-hidden border-b border-slate-300 pb-2 last:border-0 last:pb-0">
                  <div className="flex items-center gap-1 w-full min-w-0">
                    <span className="shrink-0">
                      {getFileTypeIcon(selectedFile.type)}
                    </span>
                    <span className="truncate" title={selectedFile.name}>
                      {selectedFile.name}
                    </span>
                  </div>

                  <div className="flex gap-4">
                      <span>
                        <strong>Size: </strong>
                        {formatFileSize(selectedFile.size)}
                      </span>
                      <span>
                        <strong>Type: </strong>
                        {getPrettyFileType(selectedFile.type)}
                      </span>
                  </div>
                </div>
              ))}
            </div>
          )}
          
          <div className="space-y-4">
              <Button onClick={handleIngest} disabled={isIngesting || selectedFiles.length === 0}>
                  {isIngesting ?
                      <Loader2 className="w-4 h-4 animate-spin text-emerald-400" />
                      :
                      <FileText className="w-4 h-4 text-emerald-400" />}
                  {isIngesting ? 'Processando Lotes...' : 'Processar Documento'}
              </Button>
            {ingestStatus && (
              <div className={`p-3 border-2 font-mono text-xs rounded-sm shadow-brutal-sm ${ingestStatus.type === 'success' ? 'bg-emerald-100 border-emerald-900 text-emerald-900' : 'bg-red-100 border-red-900 text-red-900'}`}>
                  <div className="flex items-start gap-2">
                    {ingestStatus.type === 'success' ? <CheckCircle className="w-4 h-4 shrink-0 mt-0.5" /> : <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />}
                    <span className="leading-tight font-bold">{ingestStatus.msg}</span>
                  </div>
              </div>
            )}
          </div>

          <div className="mt-4 md:mt-auto">
            <Button
              variant="tertiary"
              onClick={handleLogout}
              >
              <LogOut className="w-4 h-4"/>
              Sair
            </Button>
          </div>
        </div>

        {/* Main Chat Area */}
        <div className="w-full md:w-2/3 flex flex-col bg-white border-2 border-slate-900 shadow-brutal rounded-sm overflow-hidden h-[85vh]">
          {/* Output Header */}
          <div className="bg-slate-900 text-stone-100 p-3 border-b-2 border-slate-900 flex justify-between items-center">
            <span className="font-bold tracking-widest uppercase text-xs flex items-center gap-2">
               <div className="w-2 h-2 bg-emerald-500 rounded-none animate-pulse"></div>
               Terminal de Consulta
            </span>
            <span className="font-mono text-[10px] px-2 py-1 bg-slate-800 border border-slate-700 rounded-sm text-emerald-400">STATUS: ONLINE</span>
          </div>

          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto p-5 bg-stone-50">
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-slate-400 opacity-60">
                <FileText className="w-16 h-16 mb-4" />
                <p className="font-mono text-sm uppercase tracking-widest font-bold">Aguardando Input de Auditoria</p>
              </div>
            ) : (
              messages.map((m, i) => (
                <div key={i} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                  <span className="font-mono text-[10px] uppercase text-slate-500 mb-1 ml-1 font-bold">
                    {m.role === 'user' ? '>> INSPECTOR_ID_401' : '>> BRAIN_DOCS_AI'}
                  </span>
                  <div 
                    className={`max-w-[85%] p-4 rounded-sm border-2 shadow-brutal-sm whitespace-pre-wrap ${
                      m.role === 'user' 
                        ? 'bg-slate-200 border-slate-900 text-slate-900' 
                        : m.isError 
                          ? 'bg-red-100 border-red-900 text-red-900 font-mono text-xs font-bold'
                          : 'bg-white border-slate-900 text-slate-800 leading-relaxed'
                    }`}
                  >
                    {m.content}
                  </div>
                </div>
              ))
            )}
            {isChatting && (
              <div className="flex flex-col items-start w-full">
                  <span className="font-mono text-[10px] uppercase text-slate-500 mb-1 ml-1 font-bold">
                    &gt;&gt; BRAIN_DOCS_AI
                  </span>
                  <div className="p-4 bg-white rounded-sm border-2 border-slate-400 border-dashed flex gap-3 items-center w-64 text-slate-500">
                     <Loader2 className="w-4 h-4 animate-spin" />
                     <span className="font-mono text-[10px] uppercase font-bold tracking-widest">Acessando vetor...</span>
                  </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Input Area */}
          <form onSubmit={handleSendMessage} className="p-4 bg-stone-200 border-t-2 border-slate-900 flex gap-3 relative">
            <Textarea
                autoComplete="off"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Faça sua pergunta"
                onKeyDown={(e) => {
                    if (!isChatting)
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault()
                        e.currentTarget.form?.requestSubmit()
                      }
                }}
                ref={inputRef}
            />
            <Button
                variant={'secondary'}
                className={"w-fit"}
                type='submit'
                disabled={isChatting || !input.trim()}
            >
                <Send className="w-4 h-4" />
                Executar
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}