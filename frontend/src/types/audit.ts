export interface AuditMessage {
  role: "ai" | "user" | "error";
  content: string;
}

export interface AuditMeta {
  id: string;
  name: string;
  docs: number;
  date: Date;
}

export interface AuditDoc {
  id: string;
  name: string;
}

export interface Audit {
  meta: AuditMeta;
  contents: AuditMessage[];
  docs: AuditDoc[];
}