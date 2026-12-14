import ui from "../app/ui.module.css";

/** An activity node: its label, and its lifecycle transition when the projection keeps it. */
export function ActivityName({
  activity,
  lifecycle,
}: {
  activity: string;
  lifecycle: string | null | undefined;
}) {
  return (
    <>
      {activity}
      {lifecycle ? <span className={ui.meta}> · {lifecycle}</span> : null}
    </>
  );
}

export function projectionLabel(config: Record<string, unknown>): string {
  return config.projection === "activity" ? "activity only" : "activity and lifecycle";
}
