"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { MessageCircle, Search, Loader2, ExternalLink } from "lucide-react";
import { askQuestion, semanticSearch, type SearchResult } from "@/lib/api";
import { useAppState } from "@/components/AppContext";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

export function QAPanel() {
  const { selectedDocId, selectSection, structure } = useAppState();
  const [question, setQuestion] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<SearchResult[]>([]);
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [activeTab, setActiveTab] = useState<"ask" | "search">("ask");

  const askMutation = useMutation({
    mutationFn: () => askQuestion(selectedDocId!, question),
    onSuccess: (data) => {
      setAnswer(data.answer);
      setSources(data.sources);
    },
    onError: () => toast.error("Failed to get answer"),
  });

  const searchMutation = useMutation({
    mutationFn: () => semanticSearch(selectedDocId!, searchQuery),
    onSuccess: (data) => setSearchResults(data.results),
    onError: () => toast.error("Search failed"),
  });

  const findSection = (sectionId: string) => {
    if (!structure) return;
    const findInTree = (sections: typeof structure.sections): any => {
      for (const s of sections) {
        if (s.id === sectionId) return s;
        const found = findInTree(s.children);
        if (found) return found;
      }
    };
    const section = findInTree(structure.sections);
    if (section) selectSection(section);
  };

  if (!selectedDocId) {
    return (
      <div className="p-4 text-center text-muted-foreground text-xs">
        Select a document to ask questions
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      {/* Tabs */}
      <div className="flex border-b border-border">
        {(["ask", "search"] as const).map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={cn(
              "flex-1 flex items-center justify-center gap-1.5 py-2 text-xs font-medium transition-colors",
              activeTab === tab ? "border-b-2 border-primary text-primary" : "text-muted-foreground"
            )}
          >
            {tab === "ask" ? <MessageCircle className="w-3.5 h-3.5" /> : <Search className="w-3.5 h-3.5" />}
            {tab === "ask" ? "Ask AI" : "Search"}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-4 flex flex-col gap-3">
        {activeTab === "ask" && (
          <>
            <div className="flex gap-2">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && !askMutation.isPending && askMutation.mutate()}
                placeholder="Ask a question about the document..."
                className="flex-1 text-xs bg-background border border-border rounded-md px-3 py-2 outline-none focus:ring-1 focus:ring-primary"
              />
              <button
                onClick={() => askMutation.mutate()}
                disabled={!question.trim() || askMutation.isPending}
                className="px-3 py-2 rounded-md bg-primary text-primary-foreground text-xs font-medium hover:bg-primary/90 transition-colors disabled:opacity-50 shrink-0"
              >
                {askMutation.isPending ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  "Ask"
                )}
              </button>
            </div>

            {answer && (
              <div className="space-y-3">
                <div className="bg-primary/5 border border-primary/20 rounded-md p-3 text-xs leading-relaxed">
                  {answer}
                </div>
                {sources.length > 0 && (
                  <div>
                    <p className="text-[10px] text-muted-foreground uppercase tracking-wider mb-1.5">
                      Sources
                    </p>
                    <div className="space-y-1.5">
                      {sources.map((s, i) => (
                        <button
                          key={i}
                          onClick={() => findSection(s.section_id)}
                          className="w-full text-left flex items-start gap-2 p-2 rounded hover:bg-accent transition-colors"
                        >
                          <ExternalLink className="w-3 h-3 text-muted-foreground shrink-0 mt-0.5" />
                          <div>
                            <p className="text-xs font-medium">{s.section_title}</p>
                            <p className="text-[10px] text-muted-foreground line-clamp-1">{s.content}</p>
                            <p className="text-[10px] text-primary">Score: {(s.score * 100).toFixed(0)}%</p>
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </>
        )}

        {activeTab === "search" && (
          <>
            <div className="flex gap-2">
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && !searchMutation.isPending && searchMutation.mutate()}
                placeholder="Semantic search..."
                className="flex-1 text-xs bg-background border border-border rounded-md px-3 py-2 outline-none focus:ring-1 focus:ring-primary"
              />
              <button
                onClick={() => searchMutation.mutate()}
                disabled={!searchQuery.trim() || searchMutation.isPending}
                className="px-3 py-2 rounded-md bg-primary text-primary-foreground text-xs font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
              >
                {searchMutation.isPending ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Search className="w-3.5 h-3.5" />
                )}
              </button>
            </div>

            {searchResults.map((r, i) => (
              <button
                key={i}
                onClick={() => findSection(r.section_id)}
                className="w-full text-left p-3 rounded-md border border-border hover:bg-accent transition-colors space-y-1"
              >
                <div className="flex items-center justify-between">
                  <p className="text-xs font-medium">{r.section_title}</p>
                  <span className="text-[10px] text-primary">{(r.score * 100).toFixed(0)}%</span>
                </div>
                <p className="text-[10px] text-muted-foreground line-clamp-2">{r.content}</p>
                <p className="text-[10px] text-muted-foreground">Page {r.page}</p>
              </button>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
