"use client";
import React, { useState, useEffect } from "react";

interface Issue {
  id: string;
  task: string;
  status: string;
  priority: string;
  size: string;
  created_at: string;
}

interface Run {
  id: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  session_type: string;
}

interface Checkpoint {
  id: string;
  title: string;
  summary: string;
  task_status: string;
  next_step: string;
  created_at: string;
}

interface DashboardSummary {
  issues_by_status: Record<string, number>;
  total_runs: number;
  recent_events: any[];
  artifacts_by_kind: Record<string, number>;
  active_leases: number;
}

const statusColors: Record<string, string> = {
  pending: "#6b7280",
  ready: "#3b82f6",
  in_progress: "#f59e0b",
  blocked: "#ef4444",
  needs_recovery: "#f97316",
  done: "#10b981",
  failed: "#dc2626",
  active: "#10b981",
  running: "#3b82f6",
  finished: "#6366f1",
};

const priorityColors: Record<string, string> = {
  critical: "#dc2626",
  high: "#f59e0b",
  medium: "#3b82f6",
  low: "#6b7280",
};

export default function HarnessPanel() {
  const [tab, setTab] = useState<"dashboard" | "issues" | "runs" | "history">("dashboard");
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [checkpoints, setCheckpoints] = useState<Checkpoint[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchDashboard = async () => {
    try {
      const res = await fetch("/api/harness/dashboard");
      if (res.ok) {
        const data = await res.json();
        setDashboard(data);
      }
    } catch (e) {
      console.error("Dashboard fetch error:", e);
    }
  };

  const fetchIssues = async () => {
    try {
      const res = await fetch("/api/harness/issues?project_id=proj_circuit_ai");
      if (res.ok) {
        const data = await res.json();
        setIssues(data);
      }
    } catch (e) {
      console.error("Issues fetch error:", e);
    }
  };

  const fetchRuns = async () => {
    try {
      const res = await fetch("/api/harness/runs?project_id=proj_circuit_ai");
      if (res.ok) {
        const data = await res.json();
        setRuns(data);
      }
    } catch (e) {
      console.error("Runs fetch error:", e);
    }
  };

  const fetchCheckpoints = async () => {
    try {
      const res = await fetch("/api/harness/checkpoints/cp_default");
      if (res.ok) {
        const data = await res.json();
        setCheckpoints(data);
      }
    } catch (e) {
      // ignore
    }
  };

  useEffect(() => {
    setLoading(true);
    Promise.all([fetchDashboard(), fetchIssues(), fetchRuns(), fetchCheckpoints()]).then(() =>
      setLoading(false)
    );
    const interval = setInterval(fetchDashboard, 30000); // refresh every 30s
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <div style={{ padding: 20, color: "#7a8ba3", textAlign: "center" }}>
        Loading HarnessOS...
      </div>
    );
  }

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", background: "#0a0e17" }}>
      {/* Tab Bar */}
      <div style={{ display: "flex", gap: 2, padding: "4px 8px", borderBottom: "1px solid rgba(26,34,54,0.8)" }}>
        {(["dashboard", "issues", "runs", "history"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{
              padding: "6px 12px",
              fontSize: 11,
              fontWeight: tab === t ? 700 : 500,
              color: tab === t ? "#00d2ff" : "#7a8ba3",
              background: "transparent",
              border: "none",
              borderBottom: tab === t ? "2px solid #00d2ff" : "2px solid transparent",
              cursor: "pointer",
              textTransform: "capitalize",
            }}
          >
            {t}
          </button>
        ))}
      </div>

      {/* Content */}
      <div style={{ flex: 1, overflow: "auto", padding: 12 }}>
        {tab === "dashboard" && <DashboardView dashboard={dashboard} />}
        {tab === "issues" && <IssuesView issues={issues} />}
        {tab === "runs" && <RunsView runs={runs} />}
        {tab === "history" && <HistoryView checkpoints={checkpoints} />}
      </div>
    </div>
  );
}

function DashboardView({ dashboard }: { dashboard: DashboardSummary | null }) {
  if (!dashboard) return <p style={{ color: "#7a8ba3" }}>No data</p>;

  const statusEntries = Object.entries(dashboard.issues_by_status || {});
  const artifactEntries = Object.entries(dashboard.artifacts_by_kind || {});

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Stats Grid */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
        <StatCard label="Active Leases" value={dashboard.active_leases} color="#00d2ff" />
        <StatCard label="Total Runs" value={dashboard.total_runs} color="#10b981" />
        <StatCard
          label="Done Issues"
          value={dashboard.issues_by_status?.done || 0}
          color="#10b981"
        />
        <StatCard
          label="In Progress"
          value={dashboard.issues_by_status?.in_progress || 0}
          color="#f59e0b"
        />
      </div>

      {/* Issues by Status */}
      {statusEntries.length > 0 && (
        <div>
          <h4 style={{ fontSize: 11, fontWeight: 700, color: "#b0bdd0", margin: "0 0 8px", textTransform: "uppercase", letterSpacing: 0.6 }}>
            Issues by Status
          </h4>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {statusEntries.map(([status, count]) => (
              <span
                key={status}
                style={{
                  padding: "3px 8px",
                  borderRadius: 5,
                  fontSize: 10,
                  fontWeight: 600,
                  background: statusColors[status] || "#374151",
                  color: "#fff",
                }}
              >
                {status}: {count}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Artifacts */}
      {artifactEntries.length > 0 && (
        <div>
          <h4 style={{ fontSize: 11, fontWeight: 700, color: "#b0bdd0", margin: "0 0 8px", textTransform: "uppercase", letterSpacing: 0.6 }}>
            Artifacts
          </h4>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {artifactEntries.map(([kind, count]) => (
              <span
                key={kind}
                style={{
                  padding: "3px 8px",
                  borderRadius: 5,
                  fontSize: 10,
                  fontWeight: 600,
                  background: "#1e3a5f",
                  color: "#7dd3fc",
                }}
              >
                {kind}: {count}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div style={{ padding: 10, background: "rgba(17,24,39,0.6)", borderRadius: 6, border: "1px solid rgba(26,34,54,0.8)" }}>
      <div style={{ fontSize: 20, fontWeight: 800, color }}>{value}</div>
      <div style={{ fontSize: 10, color: "#7a8ba3", marginTop: 2 }}>{label}</div>
    </div>
  );
}

function IssuesView({ issues }: { issues: Issue[] }) {
  if (!issues.length) return <p style={{ color: "#7a8ba3" }}>No issues yet</p>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {issues.map((issue) => (
        <div
          key={issue.id}
          style={{
            padding: 8,
            background: "rgba(17,24,39,0.6)",
            borderRadius: 5,
            borderLeft: `3px solid ${priorityColors[issue.priority] || "#6b7280"}`,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 11, fontWeight: 600, color: "#e8ecf1" }}>
              {issue.task.length > 50 ? issue.task.slice(0, 50) + "..." : issue.task}
            </span>
            <span
              style={{
                padding: "2px 6px",
                borderRadius: 3,
                fontSize: 9,
                fontWeight: 700,
                background: statusColors[issue.status] || "#374151",
                color: "#fff",
              }}
            >
              {issue.status}
            </span>
          </div>
          <div style={{ fontSize: 9, color: "#4a5a6e", marginTop: 3 }}>
            {issue.priority} priority | {issue.size} | {new Date(issue.created_at).toLocaleString()}
          </div>
        </div>
      ))}
    </div>
  );
}

function RunsView({ runs }: { runs: Run[] }) {
  if (!runs.length) return <p style={{ color: "#7a8ba3" }}>No runs yet</p>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {runs.map((run) => (
        <div
          key={run.id}
          style={{
            padding: 8,
            background: "rgba(17,24,39,0.6)",
            borderRadius: 5,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between" }}>
            <span style={{ fontSize: 11, fontWeight: 600, color: "#e8ecf1" }}>
              {run.session_type}
            </span>
            <span
              style={{
                padding: "2px 6px",
                borderRadius: 3,
                fontSize: 9,
                fontWeight: 700,
                background: statusColors[run.status] || "#374151",
                color: "#fff",
              }}
            >
              {run.status}
            </span>
          </div>
          <div style={{ fontSize: 9, color: "#4a5a6e", marginTop: 3 }}>
            Started: {new Date(run.started_at).toLocaleString()}
            {run.finished_at && ` | Finished: ${new Date(run.finished_at).toLocaleString()}`}
          </div>
        </div>
      ))}
    </div>
  );
}

function HistoryView({ checkpoints }: { checkpoints: Checkpoint[] }) {
  if (!checkpoints.length)
    return <p style={{ color: "#7a8ba3" }}>No history yet. Generate a circuit to see activity.</p>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {checkpoints.map((cp) => (
        <div
          key={cp.id}
          style={{
            padding: 8,
            background: "rgba(17,24,39,0.6)",
            borderRadius: 5,
            borderLeft: "3px solid #00d2ff",
          }}
        >
          <div style={{ fontSize: 11, fontWeight: 700, color: "#e8ecf1" }}>{cp.title}</div>
          <div style={{ fontSize: 10, color: "#7a8ba3", marginTop: 4 }}>{cp.summary}</div>
          <div style={{ fontSize: 9, color: "#4a5a6e", marginTop: 4 }}>
            Next: {cp.next_step} | {new Date(cp.created_at).toLocaleString()}
          </div>
        </div>
      ))}
    </div>
  );
}
