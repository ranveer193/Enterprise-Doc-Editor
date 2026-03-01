"use client";

import { createContext, useContext, useState, useCallback, type ReactNode } from "react";
import type { DocRecord, DocumentStructure, Section } from "@/lib/api";

interface AppState {
  documents: DocRecord[];
  selectedDocId: string | null;
  structure: DocumentStructure | null;
  selectedSection: Section | null;
  editedSections: Record<string, string>;

  setDocuments: (docs: DocRecord[]) => void;
  selectDoc: (id: string | null) => void;
  setStructure: (s: DocumentStructure | null) => void;
  selectSection: (s: Section | null) => void;
  updateSectionContent: (id: string, content: string) => void;
  clearEdits: () => void;
}

const AppContext = createContext<AppState | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [documents, setDocuments] = useState<DocRecord[]>([]);
  const [selectedDocId, selectDoc] = useState<string | null>(null);
  const [structure, setStructure] = useState<DocumentStructure | null>(null);
  const [selectedSection, selectSection] = useState<Section | null>(null);
  const [editedSections, setEditedSections] = useState<Record<string, string>>({});

  const updateSectionContent = useCallback((id: string, content: string) => {
    setEditedSections((prev) => ({ ...prev, [id]: content }));
  }, []);

  const clearEdits = useCallback(() => setEditedSections({}), []);

  return (
    <AppContext.Provider
      value={{
        documents,
        selectedDocId,
        structure,
        selectedSection,
        editedSections,
        setDocuments,
        selectDoc,
        setStructure,
        selectSection,
        updateSectionContent,
        clearEdits,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppState() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppState must be inside AppProvider");
  return ctx;
}
