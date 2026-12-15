"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  ApiError, clearAccessToken, createRecall, getAccessToken, getAlertResolution,
  getAlerts, getCurrentUser, getDashboard, getDocument, getJob, getRecall,
  getRecallGraph, getRecallTasks, getReconciliation, getRecalls, getTrace,
  recallDecision, reviewAlert, reviewDocument, startTrace, retryJob,
  uploadDocument, runDemoSimulation, type Alert, type Dashboard, type DocumentRecord,
  type Graph, type Job, type Recall, type Reconciliation, type Resolution,
  type Task, type Trace, type UploadedDocument, type User
} from "@/lib/api";

type Tab = "Overview" | "Alerts" | "Recalls" | "Documents" | "Simulation";
const tabs: Tab[] = ["Overview", "Alerts", "Recalls", "Documents", "Simulation"];
const terminalDocument = (status: UploadedDocument["status"]) => ["REVIEW_REQUIRED", "COMPLETED", "FAILED"].includes(status);

export default function Home() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [tab, setTab] = useState<Tab>("Overview");
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [recalls, setRecalls] = useState<Recall[]>([]);
  const [selectedAlert, setSelectedAlert] = useState<Alert | null>(null);
  const [resolution, setResolution] = useState<Resolution | null>(null);
  const [selectedRecall, setSelectedRecall] = useState<Recall | null>(null);
  const [trace, setTrace] = useState<Trace | null>(null);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [reconciliation, setReconciliation] = useState<Reconciliation | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [document, setDocument] = useState<UploadedDocument | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reason, setReason] = useState("");
  const [reference, setReference] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [simulation, setSimulation] = useState<unknown>(null);
  const pollTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const documentPollTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeRecallId = useRef<string | null>(null);
  const activeDocumentId = useRef<string | null>(null);
  const requestVersion = useRef(0);
  const [retryCount, setRetryCount] = useState(0);

  const fail = useCallback((e: unknown) => {
    if (e instanceof ApiError && e.status === 401) { clearAccessToken(); router.replace("/login"); return; }
    setError(e instanceof Error ? e.message : "Request failed.");
  }, [router]);

  useEffect(() => {
    if (!getAccessToken()) { router.replace("/login"); return; }
    let active = true;
    getCurrentUser().then(async (u) => {
      const staff = u.role === "ADMIN" || u.role === "REGULATORY_OFFICER";
      const [d, r, a] = await Promise.all([getDashboard(), getRecalls(), staff ? getAlerts() : Promise.resolve({ items: [] as Alert[] })]);
      if (!active) return;
      setUser(u); setDashboard(d); setRecalls(r.items); setAlerts(a.items);
    })
      .catch((e) => { if (active) fail(e); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [fail, router]);

  useEffect(() => () => {
    if (pollTimer.current) clearTimeout(pollTimer.current);
    if (documentPollTimer.current) clearTimeout(documentPollTimer.current);
    activeRecallId.current = null;
    activeDocumentId.current = null;
  }, []);

  useEffect(() => {
    if (tab !== "Recalls" && pollTimer.current) { clearTimeout(pollTimer.current); pollTimer.current = null; }
    if (tab !== "Documents" && documentPollTimer.current) { clearTimeout(documentPollTimer.current); documentPollTimer.current = null; }
  }, [tab]);

  async function loadAlerts() {
    setLoading(true); setError("");
    try { const result = await getAlerts(); setAlerts(result.items); }
    catch (e) { fail(e); } finally { setLoading(false); }
  }
  async function chooseAlert(alert: Alert) {
    setSelectedAlert(alert); setResolution(null); setError(""); setNotice("");
    try { setResolution(await getAlertResolution(alert.id)); }
    catch (e) { fail(e); }
  }
  async function handleReviewAlert(event: FormEvent) {
    event.preventDefault();
    if (!selectedAlert || !resolution?.batch_id) { setError("Alert has no resolved batch. Manual resolution is required before review."); return; }
    setLoading(true); setError("");
    try {
      const reviewed = await reviewAlert(selectedAlert.id, { batch_id: resolution.batch_id, reason, reference });
      setSelectedAlert(reviewed); setNotice("Alert review submitted. You can now create a recall from this reviewed alert.");
    } catch (e) { fail(e); } finally { setLoading(false); }
  }
  async function handleCreateRecall() {
    if (!selectedAlert) return;
    setLoading(true); setError("");
    try {
      const created = await createRecall(selectedAlert.id);
      setSelectedRecall(created); setRecalls((old) => [created, ...old.filter((r) => r.id !== created.id)]);
      setTab("Recalls"); setNotice("Recall created from the selected alert.");
      await loadRecall(created.id);
    } catch (e) { fail(e); } finally { setLoading(false); }
  }
  async function loadRecall(id: string) {
    const version = ++requestVersion.current;
    activeRecallId.current = id;
    if (pollTimer.current) { clearTimeout(pollTimer.current); pollTimer.current = null; }
    setLoading(true); setError(""); setTrace(null); setGraph(null); setReconciliation(null); setTasks([]); setJob(null);
    try {
      const r = await getRecall(id);
      if (version !== requestVersion.current) return;
      setSelectedRecall(r);
      if (canStaffReview) {
        const [g, rec, t] = await Promise.all([getRecallGraph(id), getReconciliation(id), getRecallTasks(id)]);
        if (version !== requestVersion.current) return;
        setGraph(g); setReconciliation(rec); setTasks(t.items);
        try { setTrace(await getTrace(id)); } catch (e) { if (!(e instanceof ApiError) || e.status !== 404) throw e; }
      } else {
        const t = await getRecallTasks(id);
        if (version !== requestVersion.current) return;
        setTasks(t.items);
      }
    } catch (e) { if (version === requestVersion.current) fail(e); }
    finally { if (version === requestVersion.current) setLoading(false); }
  }
  async function doRecallAction(action: "review" | "activate" | "submit" | "close" | "reopen" | "exception") {
    if (!selectedRecall) return;
    setLoading(true); setError("");
    try {
      const updated = await recallDecision(selectedRecall.id, action, { reason, reference });
      setSelectedRecall(updated); setNotice(`Recall ${action} request accepted. Current state: ${updated.state}.`);
      await loadRecall(updated.id);
    } catch (e) { fail(e); } finally { setLoading(false); }
  }
  async function handleTrace() {
    if (!selectedRecall) return;
    setLoading(true); setError(""); setJob(null); setRetryCount(0);
    try {
      const started = await startTrace(selectedRecall.id, { reason, reference });
      setJob(started); setNotice("Trace job started. Waiting for backend worker...");
      pollTraceJob(started.id, selectedRecall.id);
    } catch (e) { fail(e); } finally { setLoading(false); }
  }
  function pollTraceJob(jobId: string, recallId: string, attempt = 0) {
    if (pollTimer.current) clearTimeout(pollTimer.current);
    if (attempt >= 90) { setError("Trace is still processing after the retry window. Refresh the recall to check its status."); return; }
    pollTimer.current = setTimeout(async () => {
      if (activeRecallId.current !== recallId || tab !== "Recalls") return;
      try {
        const current = await getJob(jobId);
        if (activeRecallId.current !== recallId || tab !== "Recalls") return;
        setJob(current);
        if (current.state === "DONE") { await loadRecall(recallId); setNotice("Trace completed. Graph, tasks and reconciliation have been refreshed."); return; }
        if (current.state === "FAILED") { setError(current.error || "Trace job failed. You can retry this failed job up to two times."); return; }
        pollTraceJob(jobId, recallId, attempt + 1);
      } catch (e) { if (activeRecallId.current === recallId) fail(e); }
    }, Math.min(1500 + attempt * 100, 5000));
  }
  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setLoading(true); setError(""); setDocument(null);
    if (documentPollTimer.current) clearTimeout(documentPollTimer.current);
    try {
      const uploaded = await uploadDocument(file); setDocument(uploaded);
      activeDocumentId.current = uploaded.id;
      setNotice(`Document uploaded (${uploaded.status}). Processing status will refresh automatically.`);
      pollDocument(uploaded.id);
    } catch (e) { fail(e); } finally { setLoading(false); }
  }
  function pollDocument(id: string, attempt = 0) {
    if (attempt >= 90) { setError("Document processing is taking longer than expected. Refresh the page to check its status."); return; }
    documentPollTimer.current = setTimeout(async () => {
      if (activeDocumentId.current !== id || tab !== "Documents") return;
      try {
        const current = await getDocument(id);
        if (activeDocumentId.current !== id || tab !== "Documents") return;
        setDocument(current);
        if (!terminalDocument(current.status)) pollDocument(id, attempt + 1);
      } catch (e) { if (activeDocumentId.current === id) fail(e); }
    }, Math.min(1500 + attempt * 100, 5000));
  }
  async function handleRetryTrace() {
    if (!job || job.state !== "FAILED" || !selectedRecall || retryCount >= 2) return;
    setLoading(true); setError("");
    try {
      const retried = await retryJob(job.id, { reason, reference });
      setRetryCount((n) => n + 1); setJob(retried);
      setNotice("Trace retry queued. Waiting for the backend worker...");
      pollTraceJob(retried.id, selectedRecall.id);
    } catch (e) { fail(e); } finally { setLoading(false); }
  }

  async function handleDocumentReview() {
    if (!document) return;
    setLoading(true); setError("");
    try { setDocument(await reviewDocument(document.id, { reason, reference })); setNotice("Document review decision submitted."); }
    catch (e) { fail(e); } finally { setLoading(false); }
  }
  async function handleSimulation() {
    setLoading(true); setError("");
    try { setSimulation(await runDemoSimulation(42)); setNotice("Synthetic simulation preview returned. It has not been imported into operational records."); }
    catch (e) { fail(e); } finally { setLoading(false); }
  }
  function logout() { clearAccessToken(); router.replace("/login"); }

  const canStaffReview = user?.role === "ADMIN" || user?.role === "REGULATORY_OFFICER";
  const canReconcile = Boolean(reconciliation && reconciliation.total !== null && reconciliation.pending === 0 && reconciliation.potential === 0 && reconciliation.unaccounted === 0 && reconciliation.evidence_pct === 100 && reconciliation.dispositions.every((item) => item.verified));
  const recallActions = selectedRecall ? (selectedRecall.state === "DRAFT" ? ["review"] : selectedRecall.state === "UNDER_REVIEW" ? ["activate"] : selectedRecall.state === "ACTIVE" || selectedRecall.state === "IN_PROGRESS" ? ["trace", ...(selectedRecall.state === "IN_PROGRESS" ? ["submit"] : [])] : selectedRecall.state === "AWAITING_VERIFICATION" ? ["close", ...(user?.role === "REGULATORY_OFFICER" ? ["exception"] : []), "reopen"] : selectedRecall.state === "CLOSED" ? ["reopen"] : []) : [];
  const decisionFields = (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="text-sm font-medium">Decision reason<input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={1024} className="mt-1 w-full rounded-lg border p-2" placeholder="Why is this decision being made?" /></label>
      <label className="text-sm font-medium">Evidence reference<input value={reference} onChange={(e) => setReference(e.target.value)} required maxLength={1024} className="mt-1 w-full rounded-lg border p-2" placeholder="Document / evidence reference" /></label>
    </div>
  );

  return (
    <main className="min-h-screen bg-slate-100 text-slate-900 md:flex">
      <aside className="bg-[#101b33] p-5 text-white md:min-h-screen md:w-64">
        <h1 className="text-2xl font-bold">RecallShield</h1><p className="mt-1 text-xs text-slate-400">AI Recall Network</p>
        <nav className="mt-7 space-y-2">{tabs.map((item) => <button key={item} onClick={() => { setTab(item); setError(""); }} className={`block w-full rounded-lg px-3 py-3 text-left text-sm ${tab === item ? "bg-blue-600" : "text-slate-300 hover:bg-white/10"}`}>{item}</button>)}</nav>
        <button onClick={logout} className="mt-8 rounded-lg bg-white/10 px-4 py-2 text-sm">Sign out</button>
      </aside>
      <section className="min-w-0 flex-1 p-5 md:p-9">
        <header className="mb-7 flex flex-wrap items-center justify-between gap-4"><div><p className="text-sm text-slate-500">RecallShield Workspace</p><h2 className="text-2xl font-bold">Recall Command Center</h2><p className="text-sm text-slate-500">Track reviewed alerts, recall actions, evidence and trace progress.</p></div><div className="text-sm"><p className="font-semibold">{user?.username || "Loading..."}</p><p className="text-slate-500">{user?.role || ""}</p></div></header>
        {dashboard?.demo && <p className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Demo environment: use synthetic, non-confidential evidence only.</p>}
        {dashboard?.mock && <p className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Backend mock services are enabled. Verify outputs before operational use.</p>}
        {error && <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>}
        {notice && <p role="status" className="mb-4 rounded-lg bg-blue-50 p-3 text-sm text-blue-800">{notice}</p>}
        {tab === "Overview" && <div className="grid gap-4 sm:grid-cols-3">{[["Regulatory alerts", dashboard?.alerts], ["Recall cases", dashboard?.recalls], ["Pending tasks", dashboard?.pending_tasks]].map(([label, value]) => <article key={String(label)} className="rounded-xl border bg-white p-5"><p className="text-sm text-slate-500">{label}</p><p className="mt-3 text-3xl font-bold">{loading ? "…" : value ?? "—"}</p></article>)}</div>}

        {tab === "Alerts" && <section className="space-y-4 rounded-xl border bg-white p-5">
          <div className="flex justify-between"><h3 className="font-bold">Regulatory alerts</h3><button onClick={() => void loadAlerts()} className="rounded border px-3 py-1 text-sm">Refresh</button></div>
          <div className="grid gap-4 lg:grid-cols-2"><div className="space-y-2">{alerts.map((a) => <button key={a.id} onClick={() => void chooseAlert(a)} className={`w-full rounded-lg border p-3 text-left ${selectedAlert?.id === a.id ? "border-blue-500 bg-blue-50" : ""}`}><span className="font-semibold">{a.product_name}</span><span className="block text-xs text-slate-500">{a.batch_number} · {a.classification} · {a.verified ? "Verified" : "Not verified"}</span></button>)}{alerts.length === 0 && <p className="text-sm text-slate-500">No alerts returned by the backend.</p>}</div>
          {selectedAlert && <div className="rounded-lg border p-4"><h4 className="font-semibold">{selectedAlert.product_name} · {selectedAlert.batch_number}</h4><p className="mt-2 text-sm">Classification: {selectedAlert.classification}</p><p className="text-sm">Source: <a className="text-blue-700 underline" href={selectedAlert.evidence.source_url} target="_blank" rel="noreferrer">Open evidence source</a></p><p className="mt-2 text-xs text-slate-500 break-all">Evidence ref: {selectedAlert.evidence.reference}</p>{resolution && <p className="mt-2 text-sm">Batch resolution: {resolution.batch_id || "Unresolved"} · Confidence {Math.round(resolution.confidence * 100)}% · {resolution.ambiguous ? "Ambiguous" : "Not ambiguous"}</p>}
            {canStaffReview && resolution?.batch_id && <form onSubmit={handleReviewAlert} className="mt-4 space-y-3">{decisionFields}<button disabled={loading || !reason.trim() || !reference.trim()} className="rounded-lg bg-blue-700 px-4 py-2 text-sm text-white">Review alert with resolved batch</button></form>}
            {selectedAlert.verified && <button onClick={() => void handleCreateRecall()} disabled={loading} className="mt-4 rounded-lg bg-emerald-700 px-4 py-2 text-sm text-white">Create recall from verified alert</button>}
            {!resolution?.batch_id && <p className="mt-3 text-sm text-amber-700">A recall cannot be created until the batch match is resolved and reviewed.</p>}
          </div>}</div>
        </section>}

        {tab === "Recalls" && <section className="space-y-4 rounded-xl border bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-bold">Recall workflow</h3><button onClick={async () => { try { const r = await getRecalls(); setRecalls(r.items); } catch(e) { fail(e); } }} className="rounded border px-3 py-1 text-sm">Refresh recalls</button></div>
          <div className="grid gap-4 lg:grid-cols-[260px_1fr]"><div className="space-y-2">{recalls.map((r) => <button key={r.id} onClick={() => void loadRecall(r.id)} className={`w-full rounded-lg border p-3 text-left ${selectedRecall?.id === r.id ? "border-blue-500 bg-blue-50" : ""}`}><span className="block font-semibold">{r.id.slice(0, 8)}…</span><span className="text-xs text-slate-500">{r.state}</span></button>)}{recalls.length === 0 && <p className="text-sm text-slate-500">No recall cases yet.</p>}</div>
          {selectedRecall && <div className="space-y-4"><div className="rounded-lg border p-4"><p className="text-xs text-slate-500">Selected recall</p><h4 className="font-bold">{selectedRecall.id}</h4><p className="text-sm">State: {selectedRecall.state}</p><p className="text-xs text-slate-500">Alert: {selectedRecall.alert_id} · Batch: {selectedRecall.batch_id}</p>{canStaffReview && decisionFields}
              {canStaffReview && <div className="mt-3 flex flex-wrap gap-2">{recallActions.filter((action) => action !== "trace").map((action) => <button key={action} onClick={() => void doRecallAction(action as "review" | "activate" | "submit" | "close" | "reopen" | "exception")} disabled={loading || !reason.trim() || !reference.trim() || (["submit","close","exception"].includes(action) && !canReconcile)} className="rounded bg-slate-800 px-3 py-2 text-xs text-white disabled:opacity-40">{action}</button>)}{(selectedRecall.state === "ACTIVE" || selectedRecall.state === "IN_PROGRESS") && <button onClick={() => void handleTrace()} disabled={loading || !reason.trim() || !reference.trim()} className="rounded bg-blue-700 px-3 py-2 text-xs text-white disabled:opacity-40">Start trace</button>}</div>}
              {canStaffReview && reconciliation && <p className="mt-3 text-xs text-slate-600">Submit/close requires a known total, zero pending, potential and unaccounted quantities, 100% evidence, and verified dispositions. Backend authorization remains authoritative.</p>}
            </div>
            {job && <div className="rounded-lg border p-3 text-sm">Trace job: <strong>{job.state}</strong> · attempts {job.attempts}{job.error && <p className="text-red-700">{job.error}</p>}{job.state === "FAILED" && canStaffReview && <button onClick={() => void handleRetryTrace()} disabled={loading || retryCount >= 2 || !reason.trim() || !reference.trim()} className="mt-2 rounded bg-amber-700 px-3 py-2 text-xs text-white disabled:opacity-40">Retry trace ({retryCount}/2)</button>}</div>}
            {canStaffReview && reconciliation && <div className="grid gap-3 sm:grid-cols-3"><Metric label="Confirmed" value={reconciliation.confirmed} unit={reconciliation.unit}/><Metric label="Potential" value={reconciliation.potential} unit={reconciliation.unit}/><Metric label="Unaccounted" value={reconciliation.unaccounted ?? "Unknown"} unit={reconciliation.unit}/><Metric label="Total" value={reconciliation.total ?? "Unknown"} unit={reconciliation.unit}/><Metric label="Verified withdrawal" value={reconciliation.verified_withdrawal} unit={reconciliation.unit}/><Metric label="Pending / overdue" value={`${reconciliation.pending} / ${reconciliation.overdue}`} unit="tasks"/></div>}
            {canStaffReview && trace && <div className="rounded-lg border p-4"><h4 className="font-semibold">Trace locations</h4><p className="text-sm">Unknown quantity: {trace.unknown ?? "Unknown"} {trace.unit}</p><ul className="mt-2 space-y-1 text-sm">{trace.locations.map((l) => <li key={l.organization_id}>{l.organization_id}: {l.quantity} {trace.unit} · {l.potential ? "Potential" : "Confirmed"} · {l.reference}</li>)}</ul></div>}
            {canStaffReview && graph && <SupplyChainGraph graph={graph} />}
            <div className="rounded-lg border p-4"><h4 className="font-semibold">Recall tasks</h4>{tasks.length ? <ul className="mt-2 space-y-2 text-sm">{tasks.map((t) => <li key={t.id} className="rounded bg-slate-50 p-2">{t.kind} · {t.quantity} · {t.potential ? "Potential match" : "Confirmed"} · {t.state} · due {new Date(t.due_at).toLocaleString()}</li>)}</ul> : <p className="mt-2 text-sm text-slate-500">No tasks returned for this recall.</p>}</div>
          </div>}</div>
        </section>}

        {tab === "Documents" && <section className="space-y-4 rounded-xl border bg-white p-5"><h3 className="font-bold">Document handling</h3><p className="text-sm text-slate-500">Upload only synthetic, non-confidential demo evidence. Files are sent as multipart field <code>file</code>.</p><form onSubmit={handleUpload} className="flex flex-wrap items-end gap-3"><label className="text-sm">Evidence file<input type="file" accept=".pdf,.png,.jpg,.jpeg,.csv" onChange={(e) => setFile(e.target.files?.[0] || null)} className="mt-1 block rounded border p-2"/></label><button disabled={!file || loading} className="rounded bg-blue-700 px-4 py-2 text-sm text-white disabled:opacity-40">Upload & process</button></form>
          {document && <div className="rounded-lg border p-4"><p className="font-semibold">Document {document.id}</p><p className="text-sm">Status: <strong>{document.status}</strong> · {document.media_type}</p><p className="break-all text-xs text-slate-500">SHA-256: {document.sha256}</p>{document.records.map((record: DocumentRecord) => <div key={record.document_id} className="mt-3 border-t pt-3"><p className="text-sm font-semibold">Extracted fields</p>{record.fields.map((f, i) => <p key={i} className="text-sm">{f.name}: {f.original} → {f.normalized || "Not normalized"} · {Math.round(f.confidence * 100)}% · {f.reference}</p>)}</div>)}
            {document.status === "REVIEW_REQUIRED" && canStaffReview && <div className="mt-4 space-y-3">{decisionFields}<button onClick={() => void handleDocumentReview()} disabled={loading || !reason.trim() || !reference.trim()} className="rounded bg-emerald-700 px-4 py-2 text-sm text-white">Complete document review</button></div>}
            {document.status === "FAILED" && <p className="mt-2 text-sm text-red-700">Processing failed. Ask an authorized operator to inspect the backend job.</p>}
          </div>}</section>}

        {tab === "Simulation" && <section className="rounded-xl border bg-white p-5"><h3 className="font-bold">Synthetic simulation preview</h3><p className="mt-2 text-sm text-slate-500">This calls the public demo endpoint only. Results are synthetic and are not imported into recall records.</p><button onClick={() => void handleSimulation()} disabled={!dashboard?.demo || !canStaffReview || loading} className="mt-4 rounded bg-amber-700 px-4 py-2 text-sm text-white disabled:opacity-40">Run seed 42 preview</button>{!dashboard?.demo && <p className="mt-2 text-sm text-amber-700">Simulation is disabled because backend demo mode is not enabled.</p>}{dashboard?.demo && !canStaffReview && <p className="mt-2 text-sm text-amber-700">Simulation is restricted to authorized staff roles.</p>}{simulation !== null && simulation !== undefined && <pre className="mt-4 max-h-96 overflow-auto rounded bg-slate-950 p-4 text-xs text-green-200">{JSON.stringify(simulation, null, 2)}</pre>}</section>}
      </section>
    </main>
  );
}
function Metric({ label, value, unit }: { label: string; value: string | number; unit: string }) {
  return <article className="rounded-lg border bg-white p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-xl font-bold">{value}</p><p className="text-xs text-slate-400">{unit}</p></article>;
}

function SupplyChainGraph({ graph }: { graph: Graph }) {
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<string | null>(null);
  const width = 760, height = 420, centerX = width / 2, centerY = height / 2;
  const radius = Math.min(width, height) * 0.34;
  const positions = graph.nodes.map((node, index) => {
    const angle = (Math.PI * 2 * index) / Math.max(graph.nodes.length, 1) - Math.PI / 2;
    return { ...node, x: centerX + Math.cos(angle) * radius, y: centerY + Math.sin(angle) * radius };
  });
  const byId = new Map(positions.map((node) => [node.id, node]));
  const focused = positions.find((node) => node.id === selectedNode);
  const focusedEdge = graph.edges.find((edge) => edge.id === selectedEdge);
  return (
    <section className="rounded-lg border bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><h4 className="font-semibold">Interactive supply-chain graph</h4><p className="text-xs text-slate-500">{graph.nodes.length} organizations · {graph.edges.length} transfers. Select a node or connection for details.</p></div>
        <button type="button" onClick={() => { setSelectedNode(null); setSelectedEdge(null); }} className="rounded border px-3 py-1 text-xs">Clear selection</button>
      </div>
      {graph.nodes.length === 0 ? <p className="mt-4 text-sm text-slate-500">No supply-chain organizations are available for this trace.</p> : (
        <div className="mt-3 overflow-x-auto">
          <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Interactive supply-chain network showing organizations and transfers" className="min-w-[560px] w-full rounded-lg bg-slate-50">
            {graph.edges.map((edge) => {
              const from = byId.get(edge.sender_id), to = edge.recipient_id ? byId.get(edge.recipient_id) : undefined;
              if (!from || !to) return null;
              const active = selectedEdge === edge.id || selectedNode === from.id || selectedNode === to.id;
              return <g key={edge.id} onClick={() => { setSelectedEdge(edge.id); setSelectedNode(null); }} className="cursor-pointer" role="button" tabIndex={0} aria-label={`Transfer ${edge.quantity} ${edge.unit} from ${from.name} to ${to.name}`} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setSelectedEdge(edge.id); setSelectedNode(null); } }}>
                <line x1={from.x} y1={from.y} x2={to.x} y2={to.y} stroke={active ? "#2563eb" : "#94a3b8"} strokeWidth={active ? 4 : 2} strokeOpacity={active || (!selectedNode && !selectedEdge) ? 1 : 0.3} />
                <circle cx={(from.x + to.x) / 2} cy={(from.y + to.y) / 2} r="5" fill={active ? "#2563eb" : "#64748b"} />
              </g>;
            })}
            {positions.map((node) => {
              const active = selectedNode === node.id;
              return <g key={node.id} onClick={() => { setSelectedNode(node.id); setSelectedEdge(null); }} className="cursor-pointer" role="button" tabIndex={0} aria-label={`Select organization ${node.name}`} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setSelectedNode(node.id); setSelectedEdge(null); } }}>
                <circle cx={node.x} cy={node.y} r={active ? 25 : 21} fill={active ? "#1d4ed8" : "#0f766e"} stroke="white" strokeWidth="3" />
                <text x={node.x} y={node.y + 4} fill="white" fontSize="11" fontWeight="700" textAnchor="middle">{node.name.slice(0, 3).toUpperCase()}</text>
                <text x={node.x} y={node.y + 39} fill="#0f172a" fontSize="11" textAnchor="middle">{node.name.length > 19 ? node.name.slice(0, 17) + "…" : node.name}</text>
              </g>;
            })}
          </svg>
        </div>
      )}
      {focused && <div className="mt-3 rounded-lg bg-blue-50 p-3 text-sm"><p className="font-semibold">{focused.name}</p><p className="break-all text-xs text-slate-600">Organization ID: {focused.id}</p><p className="mt-1 text-xs">{graph.edges.filter((edge) => edge.sender_id === focused.id || edge.recipient_id === focused.id).length} connected transfers</p></div>}
      {focusedEdge && <div className="mt-3 rounded-lg bg-slate-100 p-3 text-sm"><p className="font-semibold">Transfer details</p><p>{byId.get(focusedEdge.sender_id)?.name || focusedEdge.sender_id} → {focusedEdge.recipient_id ? byId.get(focusedEdge.recipient_id)?.name || focusedEdge.recipient_id : "Unknown recipient"}</p><p>{focusedEdge.quantity} {focusedEdge.unit}</p><p className="break-all text-xs text-slate-500">Evidence: {focusedEdge.reference}</p></div>}
      {graph.edges.some((edge) => !edge.recipient_id || !byId.has(edge.sender_id) || Boolean(edge.recipient_id && !byId.has(edge.recipient_id))) && <p className="mt-2 text-xs text-amber-700">Some transfers have unknown or unmatched endpoints and are omitted from the network view. Their records remain available in the trace data.</p>}
    </section>
  );
}
