"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { FileText, Loader2 } from "lucide-react";
import { generateSummary } from "@/lib/api";
import { useAppState } from "@/components/AppContext";
import { toast } from "sonner";

export function SummaryPanel() {
  const { selectedDocId } = useAppState();
  const [summary, setSummary] = useState("");
  const [wordCount, setWordCount] = useState(300);

  const mutation = useMutation({
    mutationFn: () => generateSummary(selectedDocId!, wordCount),
    onSuccess: (data) => setSummary(data.summary),
    onError: () => toast.error("Summary generation failed"),
  });

  if (!selectedDocId) return null;

  return (
    <div className="p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
          Executive Summary
        </h3>
        <div className="flex items-center gap-2">
          <select
            value={wordCount}
            onChange={(e) => setWordCount(Number(e.target.value))}
            className="text-xs bg-background border border-border rounded px-2 py-1 outline-none"
          >
            <option value={150}>~150 words</option>
            <option value={300}>~300 words</option>
            <option value={500}>~500 words</option>
          </select>
          <button
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-primary text-primary-foreground text-xs font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
          >
            {mutation.isPending ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FileText className="w-3.5 h-3.5" />
            )}
            Generate
          </button>
        </div>
      </div>

      {summary && (
        <div className="bg-accent/30 rounded-lg p-4 text-sm leading-relaxed border border-border">
          {summary}
        </div>
      )}
    </div>
  );
}
