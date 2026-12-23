import { useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Wrench } from "lucide-react";

export default function ToolCallTrace({ traces }) {
  const [expanded, setExpanded] = useState(false);

  if (!traces || traces.length === 0) return null;

  const hasError = traces.some((t) => t.output?.error);

  return (
    <div className="mb-2 rounded-xl border border-neutral-800 bg-neutral-950/70 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-neutral-300 hover:text-neutral-100"
      >
        <span className="flex items-center gap-2 font-medium">
          <Wrench className="h-3.5 w-3.5 text-emerald-400" />
          <span>
            {traces.length} tool call{traces.length > 1 ? "s" : ""}
          </span>
          {hasError && (
            <span className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">
              <AlertTriangle className="h-2.5 w-2.5" />
              Guardrail / Error
            </span>
          )}
        </span>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-neutral-500" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-neutral-500" />
        )}
      </button>

      {expanded && (
        <div className="space-y-2 border-t border-neutral-800 px-3 py-2">
          {traces.map((trace, idx) => {
            const isErr = Boolean(trace.output?.error);
            const isDone = trace.output !== undefined;

            return (
              <div
                key={`${trace.name}-${idx}`}
                className="rounded-lg border border-neutral-800/80 bg-neutral-900/70 p-2"
              >
                <div className="mb-1 flex items-center justify-between">
                  <span className="font-mono font-semibold text-emerald-300">{trace.name}</span>
                  {isDone ? (
                    isErr ? (
                      <span className="flex items-center gap-1 text-amber-300">
                        <AlertTriangle className="h-3 w-3" />
                        {trace.output.code || "ERROR"}
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-emerald-400">
                        <CheckCircle2 className="h-3 w-3" />
                        OK
                      </span>
                    )
                  ) : (
                    <span className="text-neutral-500">running…</span>
                  )}
                </div>

                {trace.args && Object.keys(trace.args).length > 0 && (
                  <pre className="mb-1 overflow-x-auto rounded bg-neutral-950 p-1.5 font-mono text-[11px] text-neutral-400">
                    {JSON.stringify(trace.args, null, 2)}
                  </pre>
                )}

                {isDone && (
                  <pre className="max-h-36 overflow-auto rounded bg-neutral-950 p-1.5 font-mono text-[11px] text-neutral-300">
                    {typeof trace.output === "string"
                      ? trace.output
                      : JSON.stringify(trace.output, null, 2)}
                  </pre>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
