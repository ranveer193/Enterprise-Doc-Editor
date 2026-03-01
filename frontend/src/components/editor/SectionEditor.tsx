"use client";

import { useState, useEffect, useRef } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  Wand2, CheckCircle2, AlertCircle, Loader2,
  ChevronDown, ChevronRight, Edit3, FileText, BookOpen,
} from "lucide-react";
import {
  checkGrammar, streamRewrite,
  getPdfUrl, previewEditedPdf, type GrammarMatch, type Section,
} from "@/lib/api";
import { useAppState } from "@/components/AppContext";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

const TONES = ["formal", "academic", "business", "casual", "technical"] as const;
type Tone = (typeof TONES)[number];

// ── Inline AI/grammar panel shown under a selected section ───────────────────
function EditPanel({ section }: { section: Section }) {
  const { selectedDocId, editedSections, updateSectionContent } = useAppState();
  const [tone, setTone] = useState<Tone>("formal");
  const [instruction, setInstruction] = useState("Improve clarity and readability");
  const [grammarMatches, setGrammarMatches] = useState<GrammarMatch[]>([]);
  const [streamedText, setStreamedText] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeTab, setActiveTab] = useState<"rewrite" | "grammar">("rewrite");

  const content = editedSections[section.id] ?? section.content ?? "";

  const grammarMutation = useMutation({
    mutationFn: () => checkGrammar(section.id, content, selectedDocId!),
    onSuccess: (data) => { setGrammarMatches(data.matches); setActiveTab("grammar"); },
    onError: () => toast.error("Grammar check failed — is LanguageTool running?"),
  });

  const handleStreamRewrite = async () => {
    if (!selectedDocId || !content.trim()) return;
    setIsStreaming(true);
    setStreamedText("");
    setActiveTab("rewrite");
    let full = "";
    try {
      await streamRewrite(content, instruction, tone, (chunk) => {
        full += chunk;
        setStreamedText(full);
      });
      toast.success("Rewrite ready — click Apply to use it");
    } catch {
      toast.error("Rewrite failed");
    } finally {
      setIsStreaming(false);
    }
  };

  return (
    <div className="mt-3 border border-border rounded-lg bg-card overflow-hidden shadow-sm">
      {/* Tab row */}
      <div className="flex items-center border-b border-border bg-muted/20">
        {(["rewrite", "grammar"] as const).map((tab) => (
          <button key={tab} onClick={() => setActiveTab(tab)}
            className={cn("px-3 py-1.5 text-xs font-medium capitalize transition-colors",
              activeTab === tab ? "bg-card border-b-2 border-primary text-primary" : "text-muted-foreground hover:text-foreground")}>
            {tab}
            {tab === "grammar" && grammarMatches.length > 0 && (
              <span className="ml-1 px-1.5 py-0.5 rounded-full bg-amber-500 text-white text-[10px]">
                {grammarMatches.length}
              </span>
            )}
          </button>
        ))}
        <button onClick={() => grammarMutation.mutate()} disabled={grammarMutation.isPending}
          className="ml-auto flex items-center gap-1 px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground disabled:opacity-50 transition-colors">
          {grammarMutation.isPending ? <Loader2 className="w-3 h-3 animate-spin" /> : <CheckCircle2 className="w-3 h-3" />}
          Check Grammar
        </button>
      </div>

      <div className="flex min-h-[110px]">
        {/* Content area */}
        <div className="flex-1 p-3">
          {activeTab === "rewrite" && (
            streamedText ? (
              <div className="space-y-2">
                <p className="text-[10px] text-muted-foreground uppercase tracking-wider">
                  {isStreaming ? "Generating..." : "AI Suggestion"}
                </p>
                <div className="text-xs leading-relaxed bg-primary/5 border border-primary/20 rounded p-2 font-mono">
                  {streamedText}
                  {isStreaming && <span className="animate-pulse">▌</span>}
                </div>
                {!isStreaming && (
                  <div className="flex gap-2">
                    <button onClick={() => { updateSectionContent(section.id, streamedText); setStreamedText(""); toast.success("Applied!"); }}
                      className="px-3 py-1 text-xs bg-primary text-primary-foreground rounded hover:bg-primary/90 transition-colors">
                      ✓ Apply
                    </button>
                    <button onClick={() => setStreamedText("")}
                      className="px-3 py-1 text-xs border border-border rounded hover:bg-accent transition-colors">
                      Discard
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground pt-1">
                Set tone + instruction on the right, then click <strong>AI Rewrite</strong>.
              </p>
            )
          )}

          {activeTab === "grammar" && (
            grammarMutation.isPending ? (
              <div className="flex items-center gap-2 text-muted-foreground text-xs"><Loader2 className="w-3.5 h-3.5 animate-spin" />Checking...</div>
            ) : grammarMatches.length === 0 ? (
              <div className="flex items-center gap-2 text-green-500 text-xs"><CheckCircle2 className="w-4 h-4" />No issues found</div>
            ) : (
              <div className="space-y-2 max-h-32 overflow-y-auto">
                {grammarMatches.map((m, i) => (
                  <div key={i} className="flex gap-2 p-2 rounded bg-amber-500/10 border border-amber-500/20 text-xs">
                    <AlertCircle className="w-3.5 h-3.5 text-amber-500 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-medium text-amber-600 dark:text-amber-400">{m.message}</p>
                      {m.replacements.slice(0, 3).map((r, j) => (
                        <span key={j} className="inline-block mr-1 mt-1 px-1.5 py-0.5 rounded bg-green-500/10 text-green-600 dark:text-green-400 text-[10px] font-medium">{r}</span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )
          )}
        </div>

        {/* Controls */}
        <div className="w-44 border-l border-border p-2.5 bg-muted/10 flex flex-col gap-2 shrink-0">
          <div>
            <p className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1">Tone</p>
            <div className="flex flex-col gap-0.5">
              {TONES.map((t) => (
                <button key={t} onClick={() => setTone(t)}
                  className={cn("text-xs px-2 py-0.5 rounded text-left capitalize transition-colors",
                    tone === t ? "bg-primary text-primary-foreground" : "hover:bg-accent text-muted-foreground")}>
                  {t}
                </button>
              ))}
            </div>
          </div>
          <textarea value={instruction} onChange={(e) => setInstruction(e.target.value)} rows={2}
            className="w-full text-xs bg-background border border-border rounded p-1.5 resize-none outline-none focus:ring-1 focus:ring-primary" />
          <button onClick={handleStreamRewrite} disabled={isStreaming}
            className="flex items-center justify-center gap-1 px-2 py-1.5 rounded bg-primary text-primary-foreground text-xs font-medium hover:bg-primary/90 transition-colors disabled:opacity-50 mt-auto">
            {isStreaming ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Wand2 className="w-3.5 h-3.5" />}
            AI Rewrite
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Section card in document view ─────────────────────────────────────────────
function SectionCard({ section, depth = 0 }: { section: Section; depth?: number }) {
  const { selectedSection, selectSection, editedSections, updateSectionContent } = useAppState();
  const [collapsed, setCollapsed] = useState(false);
  const isSelected = selectedSection?.id === section.id;
  const isEdited = !!editedSections[section.id];
  const content = editedSections[section.id] ?? section.content ?? "";
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (isSelected) ref.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [isSelected]);

  const headingClass = ({ 1: "text-xl font-bold", 2: "text-base font-semibold", 3: "text-sm font-semibold text-muted-foreground" } as Record<number, string>)[section.level] ?? "text-sm font-medium";

  return (
    <div ref={ref}
      className={cn("rounded-lg border transition-all",
        isSelected ? "border-primary/40 bg-primary/5 shadow-sm" : "border-transparent hover:border-border/60"
      )}
      style={{ marginLeft: `${depth * 14}px` }}>
      {/* Header */}
      <div className="flex items-start gap-2 p-3 cursor-pointer group"
        onClick={() => selectSection(isSelected ? null : section)}>
        <button onClick={(e) => { e.stopPropagation(); setCollapsed(!collapsed); }}
          className="mt-0.5 shrink-0 hover:bg-accent rounded p-0.5 transition-colors">
          {collapsed ? <ChevronRight className="w-3.5 h-3.5 text-muted-foreground" /> : <ChevronDown className="w-3.5 h-3.5 text-muted-foreground" />}
        </button>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3 className={cn(headingClass, "truncate")}>{section.title}</h3>
            {isEdited && <span className="shrink-0 text-[10px] px-1.5 py-0.5 rounded-full bg-amber-500/10 text-amber-500 border border-amber-500/20">edited</span>}
          </div>
          <p className="text-[10px] text-muted-foreground">p{section.page} · {section.word_count} words</p>
        </div>
        <Edit3 className={cn("w-3.5 h-3.5 shrink-0 mt-0.5 transition-opacity",
          isSelected ? "text-primary opacity-100" : "opacity-0 group-hover:opacity-40")} />
      </div>

      {/* Content */}
      {!collapsed && (
        <div className="px-4 pb-3">
          {content ? (
            <textarea
              value={content}
              onChange={(e) => updateSectionContent(section.id, e.target.value)}
              onClick={() => !isSelected && selectSection(section)}
              rows={Math.min(Math.max(content.split("\n").length + 1, 2), 18)}
              className={cn(
                "w-full text-sm leading-relaxed bg-transparent resize-none outline-none transition-colors font-sans",
                isSelected ? "text-foreground" : "text-muted-foreground hover:text-foreground cursor-pointer"
              )}
            />
          ) : (
            <p className="text-xs text-muted-foreground italic">Empty section</p>
          )}
          {isSelected && <EditPanel section={section} />}
        </div>
      )}

      {/* Children */}
      {!collapsed && section.children.length > 0 && (
        <div className="pb-2 space-y-1">
          {section.children.map((child) => (
            <SectionCard key={child.id} section={child} depth={1} />
          ))}
        </div>
      )}
    </div>
  );
}

// ── Main view with PDF + Document tabs ───────────────────────────────────────
export function SectionEditor() {
  const { structure, selectedDocId, editedSections } = useAppState();
  const [activeView, setActiveView] = useState<"document" | "pdf">("document");
  const [pdfMode, setPdfMode] = useState<"original" | "edited">("original");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const prevUrlRef = useRef<string | null>(null);

  const editCount = Object.keys(editedSections).length;

  // Cleanup blob URLs to avoid memory leaks
  useEffect(() => {
    return () => {
      if (prevUrlRef.current) URL.revokeObjectURL(prevUrlRef.current);
    };
  }, []);

  const handlePreviewEdited = async () => {
    if (!selectedDocId) return;
    setPreviewLoading(true);
    setPdfMode("edited");
    try {
      // Revoke old blob URL
      if (prevUrlRef.current) URL.revokeObjectURL(prevUrlRef.current);
      const url = await previewEditedPdf(selectedDocId, editedSections);
      prevUrlRef.current = url;
      setPreviewUrl(url);
    } catch (e) {
      toast.error("Preview failed — check backend");
      setPdfMode("original");
    } finally {
      setPreviewLoading(false);
    }
  };

  const switchToOriginal = () => {
    setPdfMode("original");
    setPreviewUrl(null);
  };

  if (!selectedDocId) {
    return (
      <div className="flex-1 flex items-center justify-center text-muted-foreground">
        <div className="text-center space-y-2">
          <Wand2 className="w-12 h-12 mx-auto opacity-20" />
          <p className="text-sm font-medium">No document selected</p>
          <p className="text-xs opacity-60">Upload a PDF or select one from the sidebar</p>
        </div>
      </div>
    );
  }

  if (!structure) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center text-muted-foreground space-y-3">
          <Loader2 className="w-8 h-8 animate-spin mx-auto opacity-40" />
          <p className="text-sm">Processing document...</p>
          <p className="text-xs opacity-60">Parsing, structuring, and indexing — please wait</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      {/* Tab bar */}
      <div className="flex border-b border-border bg-card/30 shrink-0 items-center">
        <button onClick={() => setActiveView("document")}
          className={cn("flex items-center gap-1.5 px-4 py-2.5 text-xs font-medium transition-colors",
            activeView === "document" ? "border-b-2 border-primary text-primary" : "text-muted-foreground hover:text-foreground")}>
          <BookOpen className="w-3.5 h-3.5" />
          Document Editor
          {editCount > 0 && (
            <span className="ml-1 px-1.5 py-0.5 rounded-full bg-amber-500 text-white text-[10px] font-medium">
              {editCount}
            </span>
          )}
        </button>
        <button onClick={() => setActiveView("pdf")}
          className={cn("flex items-center gap-1.5 px-4 py-2.5 text-xs font-medium transition-colors",
            activeView === "pdf" ? "border-b-2 border-primary text-primary" : "text-muted-foreground hover:text-foreground")}>
          <FileText className="w-3.5 h-3.5" />
          PDF View
        </button>
        <div className="ml-auto flex items-center pr-3 gap-2">
          <span className="text-xs text-muted-foreground">{structure.toc.length} sections · {structure.metadata?.page_count as number} pages</span>
        </div>
      </div>

      {/* Document editor view */}
      {activeView === "document" && (
        <div className="flex-1 overflow-y-auto">
          <div className="max-w-3xl mx-auto p-6 space-y-1.5">
            <div className="mb-5">
              <h1 className="text-2xl font-bold leading-tight">{structure.title}</h1>
            </div>
            {structure.sections.length === 0 ? (
              <div className="text-center py-16 text-muted-foreground">
                <p className="text-sm">No sections detected.</p>
                <p className="text-xs mt-1 opacity-60">Try the PDF View tab to see the raw document.</p>
              </div>
            ) : (
              structure.sections.map((s) => <SectionCard key={s.id} section={s} />)
            )}
          </div>
        </div>
      )}

      {/* PDF view */}
      {activeView === "pdf" && (
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Original vs Edited toggle bar */}
          <div className="flex items-center gap-2 px-4 py-2 border-b border-border bg-muted/20 shrink-0">
            <div className="flex items-center bg-muted rounded-lg p-0.5 gap-0.5">
              <button
                onClick={switchToOriginal}
                className={cn(
                  "px-3 py-1 text-xs rounded-md font-medium transition-colors",
                  pdfMode === "original"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}>
                Original
              </button>
              <button
                onClick={handlePreviewEdited}
                disabled={previewLoading || editCount === 0}
                className={cn(
                  "flex items-center gap-1.5 px-3 py-1 text-xs rounded-md font-medium transition-colors",
                  pdfMode === "edited"
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                  "disabled:opacity-40 disabled:cursor-not-allowed"
                )}>
                {previewLoading
                  ? <><Loader2 className="w-3 h-3 animate-spin" />Generating...</>
                  : <><Wand2 className="w-3 h-3" />Edited Preview</>}
              </button>
            </div>

            {editCount === 0 && (
              <span className="text-xs text-muted-foreground">
                Make edits in Document Editor to preview changes
              </span>
            )}
            {editCount > 0 && pdfMode === "original" && (
              <span className="text-xs text-amber-500">
                ✎ {editCount} unseen edit{editCount > 1 ? "s" : ""} — click Edited Preview to see them
              </span>
            )}
            {pdfMode === "edited" && previewUrl && (
              <span className="text-xs text-green-500">
                ✓ Showing rebuilt PDF with your edits
              </span>
            )}
          </div>

          {/* iframe */}
          <div className="flex-1 overflow-hidden bg-muted/30">
            <iframe
              key={pdfMode === "edited" ? (previewUrl ?? "loading") : "original"}
              src={pdfMode === "edited" && previewUrl ? previewUrl : getPdfUrl(selectedDocId)}
              className="w-full h-full border-0"
              title={pdfMode === "edited" ? "Edited PDF Preview" : "Original PDF"}
            />
          </div>
        </div>
      )}
    </div>
  );
}