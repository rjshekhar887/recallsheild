"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  ApiError,
  clearAccessToken,
  createRecall,
  getAccessToken,
  getDashboard,
  getCurrentUser,
  getAlerts,
  getRecalls,
  getInventory,
  getTasks,
  getNotifications,
  getAuditLogs,
  uploadDocument,
  type Dashboard,
  type User,
} from "@/lib/api";

const navigation = [
  "Overview",
  "Recall Management",
  "Regulatory Intelligence",
  "Tasks",
  "AI Document Studio",
  "Supply Chain Graph",
  "Inventory",
  "Notifications",
  "Audit & Evidence",
  "Simulation",
];

type SectionData = {
  title: string;
  data: unknown;
};

export default function Home() {
  const router = useRouter();

  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeSection, setActiveSection] = useState("Overview");

  const [sectionData, setSectionData] = useState<SectionData | null>(null);
  const [sectionLoading, setSectionLoading] = useState(false);
  const [sectionError, setSectionError] = useState("");

  const [showForm, setShowForm] = useState(false);
  const [alertId, setAlertId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");
  const [message, setMessage] = useState("");

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      setDashboard(await getDashboard());
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to load dashboard."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!getAccessToken()) {
      router.replace("/login");
      return;
    }

    getCurrentUser()
      .then(setUser)
      .catch(() => {
        clearAccessToken();
        router.replace("/login");
      });

    getDashboard()
      .then(setDashboard)
      .catch((err) => {
        setError(
          err instanceof ApiError ? err.message : "Unable to load dashboard."
        );
      })
      .finally(() => setLoading(false));
  }, [router]);

  async function openSection(section: string) {
    setActiveSection(section);
    setMessage("");
    setSectionError("");
    setSectionData(null);

    if (section === "Overview") return;

    if (section === "AI Document Studio") {
      document.getElementById("document-studio")?.scrollIntoView({
        behavior: "smooth",
      });
      return;
    }

    if (section === "Supply Chain Graph" || section === "Simulation") {
      setSectionError(
        `${section} requires its dedicated backend workflow and a valid recall selection. It is not available in this frontend version.`
      );
      return;
    }

    const loaders: Record<string, () => Promise<unknown>> = {
      "Recall Management": getRecalls,
      "Regulatory Intelligence": getAlerts,
      Tasks: getTasks,
      Inventory: getInventory,
      Notifications: getNotifications,
      "Audit & Evidence": getAuditLogs,
    };

    const loader = loaders[section];

    if (!loader) {
      setSectionError("This section is not available.");
      return;
    }

    setSectionLoading(true);

    try {
      const data = await loader();
      setSectionData({ title: section, data });
    } catch (err) {
      setSectionError(
        err instanceof ApiError ? err.message : "Unable to load this section."
      );
    } finally {
      setSectionLoading(false);
    }
  }

  async function handleCreateRecall(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setFormError("");
    setMessage("");

    try {
      await createRecall(alertId.trim());
      setMessage("Recall request submitted successfully.");
      setAlertId("");
      setShowForm(false);
      await loadDashboard();

      if (activeSection === "Recall Management") {
        await openSection("Recall Management");
      }
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Unable to submit recall."
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!selectedFile) {
      setUploadMessage("Please select a document first.");
      return;
    }

    setUploading(true);
    setUploadMessage("");

    try {
      const result = await uploadDocument(selectedFile);
      setUploadMessage(
        `Document uploaded. Backend response: ${JSON.stringify(result)}`
      );
      setSelectedFile(null);
    } catch (err) {
      setUploadMessage(
        err instanceof ApiError ? err.message : "Document upload failed."
      );
    } finally {
      setUploading(false);
    }
  }

  function logout() {
    clearAccessToken();
    router.replace("/login");
  }

  const stats = [
    ["Regulatory Alerts", dashboard?.alerts],
    ["Recall Cases", dashboard?.recalls],
    ["Pending Tasks", dashboard?.pending_tasks],
  ] as const;

  return (
    <main className="min-h-screen bg-slate-100 text-slate-900 md:flex">
      <aside className="bg-[#101b33] p-6 text-white md:min-h-screen md:w-64">
        <h1 className="text-2xl font-bold">RecallShield</h1>
        <p className="mt-1 text-xs text-slate-400">AI Recall Network</p>

        <nav className="mt-8 space-y-2">
          {navigation.map((item) => (
            <button
              key={item}
              onClick={() => void openSection(item)}
              className={`block w-full rounded-lg px-3 py-3 text-left text-sm ${
                activeSection === item
                  ? "bg-blue-600 text-white"
                  : "text-slate-300 hover:bg-white/10"
              }`}
            >
              {item}
            </button>
          ))}
        </nav>

        <button
          onClick={logout}
          className="mt-8 rounded-lg bg-white/10 px-4 py-2 text-sm"
        >
          Sign out
        </button>
      </aside>

      <section className="min-w-0 flex-1 p-5 md:p-10">
        <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm text-slate-500">RecallShield Workspace</p>
            <h2 className="mt-1 text-2xl font-bold">Recall Command Center</h2>
            <p className="mt-1 text-sm text-slate-500">
              Monitor pharmaceutical recall operations.
            </p>
          </div>

          <div className="text-sm">
            <p className="font-semibold">{user?.username || "Loading..."}</p>
            <p className="text-slate-500">{user?.role || ""}</p>
          </div>
        </header>

        {dashboard?.demo && (
          <p className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
            Demo mode is enabled. Verify records before operational decisions.
          </p>
        )}

        {dashboard?.mock && (
          <p className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
            Backend reports mock mode. Verify all records before operational use.
          </p>
        )}

        {error && (
          <div role="alert" className="mb-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <strong>Backend connection error:</strong> {error}
          </div>
        )}

        {message && (
          <p role="status" className="mb-5 rounded-lg bg-blue-50 p-3 text-sm text-blue-800">
            {message}
          </p>
        )}

        {activeSection === "Overview" && (
          <>
            <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
              <h3 className="font-bold">Live Dashboard Summary</h3>

              <div className="flex gap-2">
                <button
                  onClick={() => void loadDashboard()}
                  disabled={loading}
                  className="rounded-lg border bg-white px-4 py-2 text-sm disabled:opacity-50"
                >
                  {loading ? "Refreshing..." : "Refresh"}
                </button>

                <button
                  onClick={() => {
                    setShowForm(!showForm);
                    setFormError("");
                  }}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white"
                >
                  + New Recall
                </button>
              </div>
            </div>

            {showForm && (
              <form
                onSubmit={handleCreateRecall}
                className="mb-8 max-w-xl space-y-4 rounded-2xl border bg-white p-6 shadow-sm"
              >
                <h3 className="text-lg font-bold">Create Recall Request</h3>
                <p className="text-sm text-slate-500">
                  Enter an existing regulatory Alert ID.
                </p>

                <label htmlFor="alertId" className="block text-sm font-semibold">
                  Alert ID
                </label>

                <input
                  id="alertId"
                  required
                  value={alertId}
                  onChange={(e) => setAlertId(e.target.value)}
                  placeholder="Enter Alert ID"
                  className="w-full rounded-lg border px-4 py-3 text-sm"
                />

                {formError && (
                  <p role="alert" className="text-sm text-red-600">
                    {formError}
                  </p>
                )}

                <div className="flex gap-3">
                  <button
                    disabled={submitting}
                    className="rounded-lg bg-blue-600 px-5 py-3 text-sm font-semibold text-white disabled:opacity-50"
                  >
                    {submitting ? "Submitting..." : "Submit Recall"}
                  </button>

                  <button
                    type="button"
                    onClick={() => setShowForm(false)}
                    className="rounded-lg border px-5 py-3 text-sm"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}

            <div className="grid gap-5 sm:grid-cols-3">
              {stats.map(([label, value]) => (
                <article
                  key={label}
                  className="rounded-2xl border bg-white p-6 shadow-sm"
                >
                  <p className="text-sm text-slate-500">{label}</p>
                  <p className="mt-4 text-3xl font-bold">
                    {loading ? "..." : value ?? "—"}
                  </p>
                  <p className="mt-2 text-xs text-slate-400">
                    Backend API response
                  </p>
                </article>
              ))}
            </div>
          </>
        )}

        {activeSection !== "Overview" && (
          <section className="rounded-2xl border bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-lg font-bold">{activeSection}</h3>

              {activeSection === "Recall Management" && (
                <button
                  onClick={() => setShowForm(!showForm)}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white"
                >
                  + New Recall
                </button>
              )}

              {sectionData && (
                <button
                  onClick={() => void openSection(activeSection)}
                  className="rounded-lg border px-4 py-2 text-sm"
                >
                  Refresh data
                </button>
              )}
            </div>

            {activeSection === "Recall Management" && showForm && (
              <form
                onSubmit={handleCreateRecall}
                className="mt-5 max-w-xl space-y-4 rounded-xl border p-5"
              >
                <h4 className="font-bold">Create Recall Request</h4>
                <p className="text-sm text-slate-500">
                  Enter an existing regulatory Alert ID.
                </p>
                <input
                  required
                  value={alertId}
                  onChange={(e) => setAlertId(e.target.value)}
                  placeholder="Enter Alert ID"
                  className="w-full rounded-lg border px-4 py-3 text-sm"
                />
                {formError && (
                  <p role="alert" className="text-sm text-red-600">{formError}</p>
                )}
                <button
                  disabled={submitting}
                  className="rounded-lg bg-blue-600 px-5 py-3 text-sm text-white disabled:opacity-50"
                >
                  {submitting ? "Submitting..." : "Submit Recall"}
                </button>
              </form>
            )}

            {sectionLoading && (
              <p className="mt-5 text-sm text-slate-500">Loading backend data...</p>
            )}

            {sectionError && (
              <p role="alert" className="mt-5 rounded-lg bg-red-50 p-4 text-sm text-red-700">
                {sectionError}
              </p>
            )}

            {sectionData && (
              <div className="mt-5">
                <p className="mb-3 text-xs text-slate-500">
                  Live response from the public backend API. No sample records are added.
                </p>
                <pre className="max-h-[600px] overflow-auto rounded-xl bg-slate-950 p-5 text-xs text-green-300">
                  {JSON.stringify(sectionData.data, null, 2)}
                </pre>
              </div>
            )}

            {!sectionLoading && !sectionError && !sectionData && (
              <p className="mt-5 text-sm text-slate-500">
                Select a supported module to load its backend data.
              </p>
            )}
          </section>
        )}

        <section
          id="document-studio"
          className="mt-8 rounded-2xl border bg-white p-6 shadow-sm"
        >
          <h3 className="font-bold">AI Document Studio</h3>
          <p className="mt-2 text-sm text-slate-500">
            Upload a supporting document for backend processing and review.
          </p>

          <form onSubmit={handleUpload} className="mt-4 space-y-4">
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.doc,.docx"
              onChange={(event) =>
                setSelectedFile(event.target.files?.[0] || null)
              }
              className="block w-full rounded-lg border p-3 text-sm"
            />

            {selectedFile && (
              <p className="text-xs text-slate-500">
                Selected: {selectedFile.name}
              </p>
            )}

            <button
              type="submit"
              disabled={!selectedFile || uploading}
              className="rounded-lg bg-blue-600 px-5 py-3 text-sm font-semibold text-white disabled:opacity-50"
            >
              {uploading ? "Uploading..." : "Upload Document"}
            </button>

            {uploadMessage && (
              <p role="status" className="break-words text-sm text-slate-600">
                {uploadMessage}
              </p>
            )}
          </form>
        </section>

        <div className="mt-8 rounded-2xl border bg-white p-6">
          <h3 className="font-bold">Account Information</h3>
          <p className="mt-2 text-sm text-slate-500">
            Signed-in user: {user?.username || "Not loaded"}
          </p>
          <p className="mt-1 text-sm text-slate-500">
            Organization: {user?.organization_id || "Not available"}
          </p>
          <p className="mt-4 text-xs text-slate-400">
            No fabricated recall records are displayed here.
          </p>
        </div>
      </section>
    </main>
  );
}
