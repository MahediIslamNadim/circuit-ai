-- HarnessOS Schema Extension for Circuit AI
-- This extends the existing circuit_ai.db with HarnessOS task management

-- HarnessOS workspaces (top-level organization)
CREATE TABLE IF NOT EXISTS harness_workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'circuit_ai',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- HarnessOS projects (maps to Circuit AI projects)
CREATE TABLE IF NOT EXISTS harness_projects (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT 'hardware',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (workspace_id) REFERENCES harness_workspaces(id)
);

-- HarnessOS campaigns (group of related tasks)
CREATE TABLE IF NOT EXISTS harness_campaigns (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    name TEXT NOT NULL,
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    scope_json TEXT NOT NULL DEFAULT '{}',
    policy_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id)
);

-- HarnessOS runs (execution sessions)
CREATE TABLE IF NOT EXISTS harness_runs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    project_id NOT NULL,
    campaign_id TEXT,
    session_type TEXT NOT NULL DEFAULT 'generation',
    host TEXT NOT NULL DEFAULT 'circuit_ai',
    status TEXT NOT NULL DEFAULT 'running',
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    notes TEXT,
    FOREIGN KEY (workspace_id) REFERENCES harness_workspaces(id),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id),
    FOREIGN KEY (campaign_id) REFERENCES harness_campaigns(id)
);

-- HarnessOS milestones (major design phases)
CREATE TABLE IF NOT EXISTS harness_milestones (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    description TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('critical', 'high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'ready', 'in_progress', 'blocked', 'done', 'failed')),
    depends_on TEXT NOT NULL DEFAULT '[]',
    deadline_at TEXT,
    recipients_json TEXT NOT NULL DEFAULT '[]',
    approvals_json TEXT NOT NULL DEFAULT '[]',
    external_refs_json TEXT NOT NULL DEFAULT '[]',
    blocked_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id)
);

-- HarnessOS issues (individual work items / tasks)
CREATE TABLE IF NOT EXISTS harness_issues (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    campaign_id TEXT,
    milestone_id TEXT,
    task TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('critical', 'high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'ready', 'in_progress', 'blocked', 'needs_recovery', 'done', 'failed')),
    size TEXT NOT NULL DEFAULT 'M' CHECK (size IN ('S', 'M', 'L', 'XL')),
    depends_on TEXT NOT NULL DEFAULT '[]',
    deadline_at TEXT,
    recipients_json TEXT NOT NULL DEFAULT '[]',
    approvals_json TEXT NOT NULL DEFAULT '[]',
    external_refs_json TEXT NOT NULL DEFAULT '[]',
    policy_json TEXT NOT NULL DEFAULT '{}',
    next_best_action TEXT,
    blocked_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id),
    FOREIGN KEY (campaign_id) REFERENCES harness_campaigns(id),
    FOREIGN KEY (milestone_id) REFERENCES harness_milestones(id)
);

-- HarnessOS leases (prevent duplicate work)
CREATE TABLE IF NOT EXISTS harness_leases (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    campaign_id TEXT,
    issue_id TEXT,
    agent_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'released', 'needs_recovery', 'recovered')),
    acquired_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL,
    last_heartbeat_at TEXT,
    released_at TEXT,
    FOREIGN KEY (workspace_id) REFERENCES harness_workspaces(id),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id),
    FOREIGN KEY (campaign_id) REFERENCES harness_campaigns(id),
    FOREIGN KEY (issue_id) REFERENCES harness_issues(id)
);

-- HarnessOS checkpoints (progress snapshots)
CREATE TABLE IF NOT EXISTS harness_checkpoints (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    issue_id TEXT,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    task_status TEXT NOT NULL CHECK (task_status IN ('pending', 'ready', 'in_progress', 'blocked', 'needs_recovery', 'done', 'failed')),
    next_step TEXT NOT NULL,
    artifact_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (run_id) REFERENCES harness_runs(id),
    FOREIGN KEY (issue_id) REFERENCES harness_issues(id)
);

-- HarnessOS events (audit trail)
CREATE TABLE IF NOT EXISTS harness_events (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    issue_id TEXT,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (run_id) REFERENCES harness_runs(id),
    FOREIGN KEY (issue_id) REFERENCES harness_issues(id)
);

-- HarnessOS artifacts (generated files / outputs)
CREATE TABLE IF NOT EXISTS harness_artifacts (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    campaign_id TEXT,
    issue_id TEXT,
    kind TEXT NOT NULL,
    path TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (workspace_id) REFERENCES harness_workspaces(id),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id),
    FOREIGN KEY (campaign_id) REFERENCES harness_campaigns(id),
    FOREIGN KEY (issue_id) REFERENCES harness_issues(id)
);

-- HarnessOS memory links (semantic memory across sessions)
CREATE TABLE IF NOT EXISTS harness_memory_links (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    campaign_id TEXT,
    issue_id TEXT,
    memory_kind TEXT NOT NULL DEFAULT 'context',
    memory_ref TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (workspace_id) REFERENCES harness_workspaces(id),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id),
    FOREIGN KEY (campaign_id) REFERENCES harness_campaigns(id),
    FOREIGN KEY (issue_id) REFERENCES harness_issues(id)
);

-- HarnessOS active sessions
CREATE TABLE IF NOT EXISTS harness_active_sessions (
    token TEXT PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE,
    workspace_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    campaign_id TEXT,
    issue_id TEXT NOT NULL,
    lease_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed')),
    context_json TEXT NOT NULL DEFAULT '{}',
    begin_input_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    closed_at TEXT,
    FOREIGN KEY (run_id) REFERENCES harness_runs(id),
    FOREIGN KEY (workspace_id) REFERENCES harness_workspaces(id),
    FOREIGN KEY (project_id) REFERENCES harness_projects(id),
    FOREIGN KEY (campaign_id) REFERENCES harness_campaigns(id),
    FOREIGN KEY (issue_id) REFERENCES harness_issues(id),
    FOREIGN KEY (lease_id) REFERENCES harness_leases(id)
);

-- HarnessOS sync state
CREATE TABLE IF NOT EXISTS harness_sync_state (
    family TEXT PRIMARY KEY,
    last_source TEXT,
    last_runtime_sync_at TEXT,
    status TEXT NOT NULL DEFAULT 'idle',
    notes TEXT
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_harness_issues_project_campaign_status 
    ON harness_issues(project_id, campaign_id, status, priority);
CREATE INDEX IF NOT EXISTS idx_harness_leases_project_status_issue_expires 
    ON harness_leases(project_id, status, issue_id, expires_at);
CREATE INDEX IF NOT EXISTS idx_harness_checkpoints_issue_created_at 
    ON harness_checkpoints(issue_id, created_at);
CREATE INDEX IF NOT EXISTS idx_harness_events_issue_created_at 
    ON harness_events(issue_id, created_at);
CREATE INDEX IF NOT EXISTS idx_harness_active_sessions_project_status 
    ON harness_active_sessions(project_id, status, issue_id);
CREATE INDEX IF NOT EXISTS idx_harness_artifacts_project_kind 
    ON harness_artifacts(project_id, kind);
CREATE INDEX IF NOT EXISTS idx_harness_memory_project_kind 
    ON harness_memory_links(project_id, memory_kind);
CREATE UNIQUE INDEX IF NOT EXISTS idx_harness_leases_unique_active_issue 
    ON harness_leases(issue_id) WHERE status = 'active' AND released_at IS NULL AND issue_id IS NOT NULL;

-- Insert default workspace for Circuit AI
INSERT OR IGNORE INTO harness_workspaces (id, name, kind) 
VALUES ('ws_circuit_ai', 'Circuit AI Workspace', 'circuit_ai');

-- Insert default project
INSERT OR IGNORE INTO harness_projects (id, workspace_id, key, name, domain)
VALUES ('proj_circuit_ai', 'ws_circuit_ai', 'CIRCUIT-AI', 'Circuit AI Design Platform', 'hardware');

-- Insert default campaign
INSERT OR IGNORE INTO harness_campaigns (id, project_id, name, objective)
VALUES ('camp_main', 'proj_circuit_ai', 'Main Development', 'Autonomous circuit design and generation');

-- Insert default milestones
INSERT OR IGNORE INTO harness_milestones (id, project_id, description, priority, status)
VALUES 
    ('ms_schematic', 'proj_circuit_ai', 'Schematic Generation & Optimization', 'high', 'ready'),
    ('ms_pcb', 'proj_circuit_ai', 'PCB Layout & Routing', 'high', 'pending'),
    ('ms_bom', 'proj_circuit_ai', 'Bill of Materials Generation', 'medium', 'pending'),
    ('ms_erc', 'proj_circuit_ai', 'Electrical Rule Checking', 'critical', 'pending'),
    ('ms_manufacturing', 'proj_circuit_ai', 'Manufacturing Package (Gerber/KiCad)', 'medium', 'pending');
