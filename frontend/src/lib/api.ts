import axios from "axios";

const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const api = axios.create({
  baseURL: `${BASE}/api/v1`,
  timeout: 120_000,
});

// ─── Types ────────────────────────────────────────────────────────────────────

export interface DocRecord {
  doc_id: string;
  filename: string;
  parsed: boolean;
  indexed: boolean;
  task_id: string;
  created_at: string;
}

export interface Section {
  id: string;
  title: string;
  level: number;
  content: string;
  page: number;
  children: Section[];
  word_count: number;
}

export interface DocumentStructure {
  doc_id: string;
  title: string;
  toc: TocEntry[];
  sections: Section[];
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface TocEntry {
  id: string;
  title: string;
  level: number;
  page: number;
  depth: number;
}

export interface GrammarMatch {
  offset: number;
  length: number;
  message: string;
  rule_id: string;
  replacements: string[];
  context: string;
  category: string;
}

export interface GrammarResult {
  section_id: string;
  matches: GrammarMatch[];
}

export interface SearchResult {
  section_id: string;
  section_title: string;
  content: string;
  score: number;
  page: number;
}

export interface TaskStatus {
  task_id: string;
  status: "pending" | "processing" | "completed" | "failed";
  progress: number;
  result?: Record<string, unknown>;
  error?: string;
}

// ─── API functions ─────────────────────────────────────────────────────────

export const uploadDocument = async (file: File): Promise<{ doc_id: string; task_id: string }> => {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post("/documents/upload", form);
  return data;
};

export const listDocuments = async (): Promise<DocRecord[]> => {
  const { data } = await api.get("/documents/");
  return data;
};

export const getDocumentStructure = async (
  docId: string
): Promise<DocumentStructure | { processing: true; task: Partial<TaskStatus> }> => {
  const { data, status } = await api.get(`/documents/${docId}/structure`, {
    validateStatus: (s) => s === 200 || s === 202,
  });
  return data;
};

export const getPdfUrl = (docId: string) =>
  `${BASE}/api/v1/documents/${docId}/pdf`;

export const deleteDocument = async (docId: string): Promise<void> => {
  await api.delete(`/documents/${docId}`);
};

export const getTaskStatus = async (taskId: string): Promise<TaskStatus> => {
  const { data } = await api.get(`/tasks/${taskId}`);
  return data;
};

export const checkGrammar = async (
  sectionId: string,
  text: string,
  docId: string
): Promise<GrammarResult> => {
  const { data } = await api.post("/grammar/check", {
    section_id: sectionId,
    text,
    doc_id: docId,
  });
  return data;
};

export const rewriteSection = async (params: {
  doc_id: string;
  section_id: string;
  content: string;
  instruction: string;
  tone: string;
}): Promise<{ original: string; rewritten: string; model_used: string }> => {
  const { data } = await api.post("/editor/rewrite", params);
  return data;
};

export const generateSummary = async (
  docId: string,
  maxWords = 300
): Promise<{ summary: string; word_count: number }> => {
  const { data } = await api.post("/editor/summary", {
    doc_id: docId,
    max_words: maxWords,
  });
  return data;
};

export const askQuestion = async (
  docId: string,
  question: string
): Promise<{ answer: string; sources: SearchResult[]; model_used: string }> => {
  const { data } = await api.post("/rag/ask", { doc_id: docId, question });
  return data;
};

export const semanticSearch = async (
  docId: string,
  query: string
): Promise<{ results: SearchResult[] }> => {
  const { data } = await api.post("/rag/search", { doc_id: docId, query });
  return data;
};

export const rebuildDocument = async (params: {
  doc_id: string;
  format: "pdf" | "markdown" | "docx";
  edited_sections?: Record<string, string>;
}): Promise<Blob> => {
  const { data } = await api.post("/export/rebuild", params, {
    responseType: "blob",
  });
  return data;
};

export const previewEditedPdf = async (
  docId: string,
  editedSections: Record<string, string>
): Promise<string> => {
  // Returns an object URL pointing to the rebuilt PDF blob
  const { data } = await api.post(
    "/export/preview",
    { doc_id: docId, format: "pdf", edited_sections: editedSections },
    { responseType: "blob" }
  );
  return URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
};

export const streamRewrite = async (
  content: string,
  instruction: string,
  tone: string,
  onChunk: (chunk: string) => void
): Promise<void> => {
  // Use relative URL so it goes through Next.js proxy → avoids CORS entirely
  const response = await fetch(`/api/v1/editor/stream-rewrite`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, instruction, tone }),
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Stream failed: ${response.status} ${text}`);
  }

  const reader = response.body?.getReader();
  if (!reader) return;
  const decoder = new TextDecoder();
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    onChunk(decoder.decode(value, { stream: true }));
  }
};