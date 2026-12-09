import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { navigate } from "@/lib/router";
import { IconRail } from "./IconRail";
import { useRailOpen } from "@/lib/rail";
import { useMedia } from "@/lib/useMedia";
import type { Flow } from "@/lib/useFlow";
import type { Mode } from "./TopBar";

/** Uses the starter Studio's frame, docks, navigation and resizable panels. */
export function MediaStudioFrame({
  mode,
  onMode,
  flow,
  library,
  canvas,
  view,
  properties,
  assistant,
  assistantOpen,
  runPanel,
}: {
  runPanel?: ReactNode;
  mode: Mode;
  onMode: (mode: Mode) => void;
  flow: Flow;
  library: ReactNode;
  canvas: ReactNode;
  view: ReactNode;
  properties: ReactNode;
  assistant: ReactNode;
  assistantOpen: boolean;
}) {
  const narrow = useMedia("(max-width: 1100px)");
  const compact = useMedia("(max-width: 700px)");
  const [railOpen, toggleRail] = useRailOpen(false);
  const [rightTab, setRightTab] = useState<"step" | "assistant">("step");
  const previousAssistant = useRef(assistantOpen);
  useEffect(() => {
    if (flow.selected) setRightTab("step");
  }, [flow.selected]);
  useEffect(() => {
    if (assistantOpen && !previousAssistant.current) setRightTab("assistant");
    previousAssistant.current = assistantOpen;
  }, [assistantOpen]);
  const hasProperties = !!flow.selected;
  const right =
    mode === "design" ? hasProperties || assistantOpen : assistantOpen;
  const rightPane = right ? (
    <aside
      className="surface dock--right"
      data-tabs={(hasProperties && assistantOpen) || undefined}
      aria-label={
        mode === "design" && hasProperties && rightTab === "step"
          ? "Step properties"
          : "Assistant"
      }
    >
      {mode === "design" && hasProperties && assistantOpen && (
        <div className="dock__tabs">
          <SegmentedControl
            aria-label="Right panel"
            kind="tabs"
            size="sm"
            fullWidth
            value={rightTab}
            onChange={setRightTab}
            options={[
              { value: "step", label: "Step" },
              { value: "assistant", label: "Assistant" },
            ]}
          />
        </div>
      )}
      {mode === "design" && hasProperties && (
        <div
          className="dock__pane"
          hidden={assistantOpen && rightTab !== "step"}
        >
          {properties}
        </div>
      )}
      {assistantOpen && (
        <div
          className="dock__pane"
          hidden={
            mode === "design" && hasProperties && rightTab !== "assistant"
          }
        >
          {assistant}
        </div>
      )}
    </aside>
  ) : null;
  const rail = (
    <IconRail
      active="optimization"
      onChange={(id) =>
        id === "optimization"
          ? onMode("design")
          : id === "console"
            ? navigate("/console")
            : undefined
      }
      expanded={railOpen}
      onToggle={toggleRail}
    />
  );
  return mode === "design" ? (
    <main className="studio__design" aria-label="Design">
      <ResizablePanelGroup
        key={narrow ? "narrow" : "wide"}
        direction="horizontal"
        className="studio__body"
      >
        <ResizablePanel
          id={railOpen ? "media-library-expanded" : "media-library"}
          defaultSize={railOpen ? 31 : 22}
          minSize={narrow ? 32 : 18}
          maxSize={narrow ? 52 : 45}
          style={{ minWidth: compact ? "min(320px, calc(100vw - 24px))" : (railOpen ? 212 : 48) + 248 }}
        >
          <aside className="surface dock media-library-dock" aria-label="Library">
            {rail}
            {library}
          </aside>
        </ResizablePanel>
        <ResizableHandle aria-label="Resize the library" />
        <ResizablePanel
          id={
            right && !narrow ? "media-canvas-with-properties" : "media-canvas"
          }
          minSize={compact ? 0 : 25}
        >
          <ResizablePanelGroup direction="vertical" className="studio__stack">
            <ResizablePanel
              id={runPanel ? "media-canvas-short" : "media-canvas-tall"}
              minSize={30}
            >
              <section className="canvas" aria-label="Flow">
                {canvas}
              </section>
            </ResizablePanel>
            {runPanel && <ResizableHandle aria-label="Resize the run panel" />}
            {runPanel && (
              <ResizablePanel
                id="media-run-panel"
                defaultSize={36}
                minSize={20}
                maxSize={70}
              >
                <aside className="surface dock--bottom" aria-label="Test runs">
                  {runPanel}
                </aside>
              </ResizablePanel>
            )}
          </ResizablePanelGroup>
        </ResizablePanel>
        {right && !narrow && (
          <ResizableHandle aria-label="Resize the properties" />
        )}
        {right && !narrow && (
          <ResizablePanel
            id="media-properties"
            defaultSize={28}
            minSize={22}
            maxSize={45}
          >
            {rightPane}
          </ResizablePanel>
        )}
      </ResizablePanelGroup>
      {narrow && rightPane && (
        <div className="studio__overlay">{rightPane}</div>
      )}
    </main>
  ) : (
    <div className="studio__page">
      <ResizablePanelGroup
        key={narrow ? "narrow" : "wide"}
        direction="horizontal"
        className="studio__body"
      >
        <ResizablePanel id="media-page" minSize={40}>
          <main className="surface dock studio__view">
            {rail}
            <div className="media-shared-view">{view}</div>
          </main>
        </ResizablePanel>
        {right && !narrow && (
          <ResizableHandle aria-label="Resize the assistant" />
        )}
        {right && !narrow && (
          <ResizablePanel
            id="media-page-assistant"
            defaultSize={28}
            minSize={22}
            maxSize={45}
          >
            {rightPane}
          </ResizablePanel>
        )}
      </ResizablePanelGroup>
      {narrow && rightPane && (
        <div className="studio__overlay">{rightPane}</div>
      )}
    </div>
  );
}
