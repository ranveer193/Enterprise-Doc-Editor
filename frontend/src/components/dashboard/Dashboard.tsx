"use client";

import { useState } from "react";
import { AppProvider } from "@/components/AppContext";
import { TopBar } from "@/components/dashboard/TopBar";
import { Sidebar } from "@/components/dashboard/Sidebar";
import { SectionEditor } from "@/components/editor/SectionEditor";
import { QAPanel } from "@/components/editor/QAPanel";
import { UploadModal } from "@/components/dashboard/UploadModal";

export function Dashboard() {
  const [uploadOpen, setUploadOpen] = useState(false);

  return (
    <AppProvider>
      <div className="h-screen flex flex-col overflow-hidden bg-background">
        <TopBar onUploadClick={() => setUploadOpen(true)} />

        <div className="flex flex-1 overflow-hidden">
          <Sidebar onUploadClick={() => setUploadOpen(true)} />

          {/* Scrollable document + right AI panel */}
          <main className="flex-1 flex overflow-hidden">
            <SectionEditor />

            <div className="w-72 border-l border-border bg-card/20 flex flex-col shrink-0 overflow-hidden">
              <div className="p-3 border-b border-border shrink-0">
                <h2 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                  Document AI
                </h2>
              </div>
              <div className="flex-1 overflow-hidden">
                <QAPanel />
              </div>
            </div>
          </main>
        </div>

        <UploadModal open={uploadOpen} onClose={() => setUploadOpen(false)} />
      </div>
    </AppProvider>
  );
}
