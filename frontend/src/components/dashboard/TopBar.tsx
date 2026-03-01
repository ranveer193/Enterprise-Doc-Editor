"use client";

import { useTheme } from "next-themes";
import { Moon, Sun, Upload, Download, Cpu, Activity } from "lucide-react";
import { useAppState } from "@/components/AppContext";
import { rebuildDocument } from "@/lib/api";
import { toast } from "sonner";
import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";

export function TopBar({ onUploadClick }: { onUploadClick: () => void }) {
  const { theme, setTheme } = useTheme();
  const { selectedDocId, editedSections, structure } = useAppState();
  const [exporting, setExporting] = useState(false);
  // Fix hydration: don't render theme icon until mounted on client
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const handleExport = async (format: "pdf" | "markdown" | "docx") => {
    if (!selectedDocId) return;
    setExporting(true);
    try {
      const blob = await rebuildDocument({
        doc_id: selectedDocId,
        format,
        edited_sections: editedSections,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${structure?.title || "document"}.${format === "markdown" ? "md" : format}`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`Exported as ${format.toUpperCase()}`);
    } catch {
      toast.error("Export failed — check backend logs");
    } finally {
      setExporting(false);
    }
  };

  return (
    <header className="h-14 border-b border-border flex items-center px-4 gap-3 bg-card/50 backdrop-blur-sm sticky top-0 z-10">
      <div className="flex items-center gap-2 mr-auto">
        <Cpu className="w-5 h-5 text-primary" />
        <span className="font-semibold text-sm tracking-tight">
          Doc<span className="text-primary">Intelligence</span>
        </span>
      </div>

      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Activity className="w-3.5 h-3.5" />
        <span className="hidden sm:inline">Ready</span>
      </div>

      <button
        onClick={onUploadClick}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-primary text-primary-foreground text-xs font-medium hover:bg-primary/90 transition-colors"
      >
        <Upload className="w-3.5 h-3.5" />
        Upload PDF
      </button>

      {selectedDocId && (
        <div className="relative group">
          <button className={cn(
            "flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-border text-xs font-medium hover:bg-accent transition-colors",
            exporting && "opacity-50 cursor-wait"
          )}>
            <Download className="w-3.5 h-3.5" />
            Export
          </button>
          <div className="absolute right-0 top-full mt-1 w-32 rounded-md border border-border bg-card shadow-lg opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all z-50">
            {(["pdf", "markdown", "docx"] as const).map((fmt) => (
              <button key={fmt} onClick={() => handleExport(fmt)}
                className="w-full text-left px-3 py-2 text-xs hover:bg-accent transition-colors first:rounded-t-md last:rounded-b-md">
                {fmt.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Only render after mount to avoid hydration mismatch */}
      {mounted && (
        <button
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          className="p-1.5 rounded-md hover:bg-accent transition-colors"
        >
          {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>
      )}
    </header>
  );
}
