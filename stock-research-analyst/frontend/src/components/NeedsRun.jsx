import { useResearch } from "../state/ResearchContext.jsx";
import { Button, Card, Empty, Skeleton } from "./ui.jsx";
import Icon from "./Icon.jsx";

/** Shown on an analysis page until its agent has produced a result. */
export default function NeedsRun({ agent, about }) {
  const { runAnalysis, running, progress, history, loading, workflow } = useResearch();
  const state = progress[agent]?.state;
  if (running && state !== "skipped") {
    const text = state === "running" ? "This agent is running now."
      : state === "retrying" ? `Retrying after a problem: ${progress[agent].error}`
      : "Waiting for the earlier agents to finish.";
    return (
      <Card className="p-5" role="status">
        <p className="mb-4 text-sm text-muted">{text}</p>
        <Skeleton className="h-64" />
      </Card>
    );
  }
  const ready = !!history?.bars?.length && !loading;
  const skipped = state === "skipped";
  return (
    <Card>
      <Empty icon="play"
             title={skipped ? "Not part of this research plan" : "Run the research to see this analysis"}
             text={skipped ? `Your question narrowed the plan to: ${(workflow?.plan ?? []).join(", ")}. Run again without a focus to include this analysis.` : about}
             action={<Button variant="primary" onClick={runAnalysis} disabled={!ready}><Icon name="play" size={16} />Run research</Button>} />
    </Card>
  );
}
