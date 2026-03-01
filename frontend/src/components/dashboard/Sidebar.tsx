"use client";

import { useEffect, useState } from "react";
import { FileText, ChevronRight, ChevronDown, Trash2, RefreshCw, Loader2, CheckCircle2, AlertCircle } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listDocuments, getDocumentStructure, deleteDocument, getTaskStatus, type Section, type DocumentStructure } from "@/lib/api";
import { useAppState } from "@/components/AppContext";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

// ── Task progress bar shown while document is processing ────────────────────
function ProcessingBadge({ taskId }: { taskId: string }) {
  const { data: task } = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => getTaskStatus(taskId),
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status === "completed" || status === "failed" ? false : 1500;
    },
    enabled: !!taskId,
  });

  if (!task) return <span className="text-[10px] text-amber-500 animate-pulse">⏳</span>;
  if (task.status === "completed") return <CheckCircle2 className="w-3 h-3 text-green-500" />;
  if (task.status === "failed") return <AlertCircle className="w-3 h-3 text-destructive" />;

  const pct = Math.round((task.progress ?? 0) * 100);
  return (
    <div className="flex items-center gap-1">
      <div className="w-12 h-1.5 bg-muted rounded-full overflow-hidden">
        <div
          className="h-full bg-primary transition-all duration-500 rounded-full"
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="text-[10px] text-muted-foreground">{pct}%</span>
    </div>
  );
}

// ── Section tree item ────────────────────────────────────────────────────────
function SectionTreeItem({ section, depth = 0 }: { section: Section; depth?: number }) {
  const { selectedSection, selectSection } = useAppState();
  const [open, setOpen] = useState(depth === 0);
  const hasChildren = section.children.length > 0;
  const isSelected = selectedSection?.id === section.id;

  return (
    <div>
      <button
        onClick={() => { selectSection(section); if (hasChildren) setOpen((o) => !o); }}
        className={cn(
          "w-full flex items-center gap-1 py-1 rounded text-xs text-left transition-colors hover:bg-accent",
          isSelected && "bg-primary/10 text-primary font-medium"
        )}
        style={{ paddingLeft: `${8 + depth * 10}px`, paddingRight: "8px" }}
      >
        {hasChildren
          ? (open ? <ChevronDown className="w-3 h-3 shrink-0 text-muted-foreground" /> : <ChevronRight className="w-3 h-3 shrink-0 text-muted-foreground" />)
          : <span className="w-3" />}
        <span className="truncate flex-1 leading-5">{section.title}</span>
        <span className="text-[10px] text-muted-foreground shrink-0">p{section.page}</span>
      </button>
      {open && hasChildren && section.children.map((c) => (
        <SectionTreeItem key={c.id} section={c} depth={depth + 1} />
      ))}
    </div>
  );
}

// ── Main sidebar ─────────────────────────────────────────────────────────────
export function Sidebar({ onUploadClick }: { onUploadClick: () => void }) {
  const { selectedDocId, selectDoc, setStructure, selectSection, clearEdits } = useAppState();
  const qc = useQueryClient();

  const { data: docs = [], isLoading } = useQuery({
    queryKey: ["documents"],
    queryFn: listDocuments,
    refetchInterval: 3000,
  });

  // Find selected doc record to get its task_id
  const selectedDoc = docs.find((d) => d.doc_id === selectedDocId);

  // Poll task for selected doc
  const { data: activeTask } = useQuery({
    queryKey: ["task", selectedDoc?.task_id],
    queryFn: () => getTaskStatus(selectedDoc!.task_id),
    enabled: !!selectedDoc?.task_id && !selectedDoc?.indexed,
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "completed" || s === "failed" ? false : 1500;
    },
  });

  // Structure query — retries aggressively while processing
  const structureQuery = useQuery({
    queryKey: ["structure", selectedDocId],
    queryFn: () => getDocumentStructure(selectedDocId!),
    enabled: !!selectedDocId,
    refetchInterval: (q) => {
      // If we got a 202 (processing) response, keep polling
      const data = q.state.data as any;
      if (!data || data?.processing) return 2000;
      return false; // Got real structure, stop polling
    },
    retry: 10,
    retryDelay: 2000,
  });

  // Sync structure to context when we get real data (not 202)
  useEffect(() => {
    const data = structureQuery.data as any;
    if (data && !data.processing) {
      setStructure(data as DocumentStructure);
      // Invalidate docs list to update indexed status
      qc.invalidateQueries({ queryKey: ["documents"] });
    }
  }, [structureQuery.data, setStructure, qc]);

  const deleteMutation = useMutation({
    mutationFn: deleteDocument,
    onSuccess: () => {
      toast.success("Document deleted");
      selectDoc(null);
      setStructure(null);
      selectSection(null);
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const handleSelectDoc = (docId: string) => {
    if (docId === selectedDocId) return;
    clearEdits();
    selectDoc(docId);
    setStructure(null);
    selectSection(null);
  };

  const structureData = structureQuery.data as any;
  const structure = structureData && !structureData.processing ? structureData as DocumentStructure : null;
  const isProcessing = !structure && !!selectedDocId;
  const taskProgress = activeTask?.progress ?? (structureData?.task?.progress ?? 0);
  const taskPct = Math.round(taskProgress * 100);

  return (
    <aside className="w-60 border-r border-border flex flex-col bg-card/30 shrink-0 overflow-hidden">
      {/* Documents list */}
      <div className="p-3 border-b border-border shrink-0">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Documents</h2>
          <button onClick={() => qc.invalidateQueries({ queryKey: ["documents"] })}
            className="p-1 rounded hover:bg-accent transition-colors">
            <RefreshCw className="w-3 h-3 text-muted-foreground" />
          </button>
        </div>

        {isLoading ? (
          <div className="flex items-center gap-2 text-xs text-muted-foreground py-2">
            <Loader2 className="w-3 h-3 animate-spin" /> Loading...
          </div>
        ) : docs.length === 0 ? (
          <div className="text-center py-4">
            <FileText className="w-7 h-7 text-muted-foreground mx-auto mb-2 opacity-40" />
            <p className="text-xs text-muted-foreground mb-2">No documents yet</p>
            <button onClick={onUploadClick}
              className="text-xs px-3 py-1.5 bg-primary text-primary-foreground rounded-md hover:bg-primary/90">
              Upload PDF
            </button>
          </div>
        ) : (
          <div className="space-y-0.5 max-h-44 overflow-y-auto">
            {docs.map((doc) => (
              <div key={doc.doc_id}
                className={cn(
                  "group flex items-center gap-2 px-2 py-1.5 rounded-md cursor-pointer transition-colors hover:bg-accent",
                  selectedDocId === doc.doc_id && "bg-primary/10"
                )}
                onClick={() => handleSelectDoc(doc.doc_id)}>
                <FileText className="w-3.5 h-3.5 shrink-0 text-muted-foreground" />
                <span className="text-xs truncate flex-1">{doc.filename}</span>
                {doc.task_id && !doc.indexed
                  ? <ProcessingBadge taskId={doc.task_id} />
                  : doc.indexed
                    ? <CheckCircle2 className="w-3 h-3 text-green-500 shrink-0" />
                    : null}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    if (confirm("Delete this document?")) deleteMutation.mutate(doc.doc_id);
                  }}
                  className="opacity-0 group-hover:opacity-100 p-0.5 hover:text-destructive transition-all">
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Section tree or processing state */}
      <div className="flex-1 overflow-y-auto p-2">
        {isProcessing && (
          <div className="p-3 space-y-3">
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
              <span>
                {taskPct < 40 ? "Parsing PDF..." : taskPct < 70 ? "Structuring..." : "Building index..."}
              </span>
            </div>
            <div className="w-full h-1.5 bg-muted rounded-full overflow-hidden">
              <div
                className="h-full bg-primary rounded-full transition-all duration-700"
                style={{ width: `${Math.max(taskPct, 5)}%` }}
              />
            </div>
            <p className="text-[10px] text-muted-foreground">{taskPct}% complete</p>
          </div>
        )}

        {structure && (
          <>
            <h2 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider px-2 py-1.5">
              Sections ({structure.toc.length})
            </h2>
            <div className="space-y-0.5">
              {structure.sections.map((s) => (
                <SectionTreeItem key={s.id} section={s} />
              ))}
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
