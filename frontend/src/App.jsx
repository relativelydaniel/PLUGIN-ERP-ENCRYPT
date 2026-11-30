import { useCallback, useEffect, useState } from "react";

function csrfToken() {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")[1];
}

async function api(path, options = {}) {
  const method = options.method || "GET";
  const headers = { ...(options.headers || {}) };
  if (options.body) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRFToken"] = csrfToken() || "";

  const response = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: "same-origin",
  });
  if (response.status === 204) return null;

  const responseText = await response.text();
  if (!responseText.trim()) {
    throw new Error(
      `Server returned an empty response for ${method} ${path} (HTTP ${response.status}).`,
    );
  }

  let body;
  try {
    body = JSON.parse(responseText);
  } catch {
    throw new Error(
      `Server returned a non-JSON response for ${method} ${path} (HTTP ${response.status}).`,
    );
  }

  if (!response.ok) {
    const message = body?.detail || (
      body && typeof body === "object" ? Object.values(body).flat().join(" ") : ""
    );
    throw new Error(message || `Request ${method} ${path} failed (HTTP ${response.status}).`);
  }
  return body;
}

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadUser = useCallback(async () => {
    try {
      const current = await api("/api/auth/me/");
      setUser(current);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    api("/api/auth/csrf/").then(loadUser).catch((reason) => {
      setError(reason.message);
      setLoading(false);
    });
  }, [loadUser]);

  async function signIn(event) {
    event.preventDefault();
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      const result = await api("/api/auth/login/", {
        method: "POST",
        body: JSON.stringify({
          username: form.get("username"),
          password: form.get("password"),
        }),
      });
      setUser(result);
    } catch (reason) {
      setError(reason.message);
    }
  }

  async function signOut() {
    try {
      await api("/api/auth/logout/", { method: "POST" });
      setUser(null);
    } catch (reason) {
      setError(reason.message);
    }
  }

  if (loading) return <main className="p-10 font-mono text-sm">LOADING WORKSPACE…</main>;
  if (!user) {
    return (
      <main className="grid min-h-screen place-items-center px-5">
        <form onSubmit={signIn} className="w-full max-w-sm border border-ink bg-white p-8">
          <p className="font-mono text-xs uppercase tracking-[0.2em]">Encrypt / OS</p>
          <h1 className="mt-8 text-4xl font-bold tracking-tight">Sign in.</h1>
          <label className="mt-8 block text-xs font-bold uppercase">Username</label>
          <input name="username" required autoComplete="username" className="field" />
          <label className="mt-5 block text-xs font-bold uppercase">Password</label>
          <input name="password" type="password" required autoComplete="current-password" className="field" />
          {error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}
          <button className="mt-7 w-full bg-ink px-4 py-3 text-sm font-bold text-white hover:bg-slate-700">
            Enter workspace <span aria-hidden="true">↗</span>
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto min-h-screen max-w-6xl px-5 py-7 sm:px-10">
      <header className="flex items-center justify-between border-b border-ink pb-4">
        <a href="/" className="font-mono text-xs font-bold uppercase tracking-[0.2em]">Encrypt / 360</a>
        <div className="flex items-center gap-4 text-xs">
          <span className="font-mono uppercase">{user.role}</span>
          <span>{user.username}</span>
          <button onClick={signOut} className="underline underline-offset-4">Sign out</button>
        </div>
      </header>
      <section className="grid gap-8 py-12 md:grid-cols-[1fr_auto] md:items-end">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em]">Workspace / Proposals</p>
          <h1 className="mt-4 max-w-2xl text-5xl font-bold leading-[0.95] tracking-tight sm:text-7xl">
            Ideas into production.
          </h1>
        </div>
        <span className="w-fit bg-signal px-3 py-2 font-mono text-xs uppercase">
          {user.role === "ADMIN" ? "Review desk" : "Creator desk"}
        </span>
      </section>
      {error && <p role="alert" className="mb-5 border border-red-700 p-3 text-sm text-red-800">{error}</p>}
      {user.role === "ADMIN" ? (
        <ProposalQueue onError={setError} />
      ) : (
        <ProposalForm onError={setError} />
      )}
      <footer className="mt-20 border-t border-ink py-4 font-mono text-[10px] uppercase tracking-widest">
        Data isolated by workspace · London / UK
      </footer>
    </main>
  );
}

function ProposalQueue({ onError }) {
  const [proposals, setProposals] = useState([]);
  const [scores, setScores] = useState({});
  const [empty, setEmpty] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const response = await api("/api/proposals/queue/");
      setProposals(response.results);
      setEmpty(response.results.length === 0);
    } catch (reason) {
      onError(reason.message);
    }
  }, [onError]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function revealScore(id) {
    if (scores[id] !== undefined) return;
    try {
      const result = await api(`/api/proposals/${id}/priority/`);
      setScores((current) => ({ ...current, [id]: result.priority_score }));
    } catch (reason) {
      onError(reason.message);
    }
  }

  async function review(id, decision) {
    try {
      await api(`/api/proposals/${id}/review/`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      await refresh();
    } catch (reason) {
      onError(reason.message);
    }
  }

  return (
    <section>
      <div className="mb-3 grid grid-cols-[3rem_1fr_auto] border-b border-ink py-2 font-mono text-[10px] uppercase tracking-wider sm:grid-cols-[4rem_1fr_10rem_12rem]">
        <span>No.</span><span>Proposal</span><span className="hidden sm:block">Budget · GBP</span><span>Review</span>
      </div>
      {empty && <p className="py-12 font-mono text-sm">NO PENDING PROPOSALS</p>}
      {proposals.map((proposal, index) => (
        <article
          key={proposal.id}
          tabIndex={0}
          onMouseEnter={() => revealScore(proposal.id)}
          onFocus={() => revealScore(proposal.id)}
          className="group grid grid-cols-[3rem_1fr_auto] items-center gap-2 border-b border-black/20 py-5 sm:grid-cols-[4rem_1fr_10rem_12rem]"
        >
          <span className="font-mono text-xs text-black/50">{String(index + 1).padStart(2, "0")}</span>
          <div>
            <h2 className="font-semibold">{proposal.title}</h2>
            <p className="mt-1 font-mono text-[10px] uppercase text-black/55">
              {proposal.submitted_by} · {scores[proposal.id] === undefined ? "Hover to reveal score" : `Priority ${scores[proposal.id]}`}
            </p>
          </div>
          <span className="hidden font-mono text-sm sm:block">£{Number(proposal.est_budget).toLocaleString("en-GB")}</span>
          <div className="flex gap-2">
            <button onClick={() => review(proposal.id, "APPROVED")} className="bg-signal px-3 py-2 text-xs font-bold">Approve</button>
            <button onClick={() => review(proposal.id, "REJECTED")} className="border border-ink px-3 py-2 text-xs">Reject</button>
          </div>
        </article>
      ))}
    </section>
  );
}

function ProposalForm({ onError }) {
  const [submitted, setSubmitted] = useState(false);

  async function submit(event) {
    event.preventDefault();
    onError("");
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    try {
      await api("/api/proposals/submit/", {
        method: "POST",
        body: JSON.stringify({
          title: form.get("title"),
          project_type: form.get("project_type"),
          genre: form.get("genre"),
          duration: Number(form.get("duration")),
          description: form.get("description"),
          est_budget: form.get("est_budget"),
        }),
      });
      formElement.reset();
      setSubmitted(true);
    } catch (reason) {
      onError(reason.message);
    }
  }

  return (
    <form onSubmit={submit} className="grid max-w-3xl gap-5 border-t border-ink pt-6 sm:grid-cols-2">
      <label className="text-xs font-bold uppercase">Project title
        <input name="title" required maxLength={60} className="field" />
      </label>
      <label className="text-xs font-bold uppercase">Format
        <select name="project_type" className="field">
          <option value="tv">TV series</option><option value="video">Video</option><option value="film">Film</option>
        </select>
      </label>
      <label className="text-xs font-bold uppercase">Genre
        <input name="genre" required maxLength={50} className="field" />
      </label>
      <label className="text-xs font-bold uppercase">Duration · months
        <input name="duration" type="number" min="1" required className="field" />
      </label>
      <label className="text-xs font-bold uppercase sm:col-span-2">Estimated budget · GBP
        <input name="est_budget" type="number" min="0" step="0.01" required className="field" />
      </label>
      <label className="text-xs font-bold uppercase sm:col-span-2">Description
        <textarea name="description" rows="4" maxLength="250" required className="field resize-y" />
      </label>
      {submitted && <p role="status" className="text-sm font-bold sm:col-span-2">Proposal sent for review.</p>}
      <button className="w-fit bg-ink px-5 py-3 text-sm font-bold text-white hover:bg-slate-700">
        Submit proposal <span aria-hidden="true">↗</span>
      </button>
    </form>
  );
}
