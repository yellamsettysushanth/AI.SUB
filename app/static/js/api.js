// All communication with the server.

export class ApiError extends Error {
  constructor(code, message, details) { super(message); this.code = code; this.details = details; }
}
const OFFLINE = "The app isn't responding. Check that its window is still open, then try again.";

async function request(method, url, body, extra = {}) {
  let response;
  try {
    response = await fetch(url, {
      method, credentials: "same-origin", ...extra,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("offline", OFFLINE);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data?.ok) throw new ApiError(data?.error?.code || "server_error", data?.error?.message || "Something went wrong on the server.", data?.error?.details);
  return data;
}

let configPromise = null;
export const api = {
  config() {
    configPromise ||= request("GET", "/api/config").catch((err) => { configPromise = null; throw err; });
    return configPromise;
  },
  jobs: () => request("GET", "/api/jobs").then((d) => d.jobs),
  job: (id) => request("GET", `/api/jobs/${id}`).then((d) => d.job),
  startUpload: (info) => request("POST", "/api/upload", info),
  transcribe: (id, options) => request("POST", "/api/transcribe", { job_id: id, ...options }).then((d) => d.job),
  cancel: (id) => request("POST", `/api/jobs/${id}/cancel`, {}).then((d) => d.job),
  remove: (id) => request("DELETE", `/api/jobs/${id}`),
  subtitles: (id) => request("GET", `/api/subtitles/${id}`),
  saveSubtitles: (id, data, extra) => request("PUT", `/api/subtitles/${id}`, data, extra),
  export: (id, quality) => request("POST", "/api/export", { job_id: id, quality }).then((d) => d.job),
  media: (id, kind, version = "") => `/api/media/${id}/${kind}${version ? `?v=${version}` : ""}`,
  download: (id) => `/api/download/${id}`,

  /** Send one piece of a file. XMLHttpRequest is used because it reports real upload progress. */
  sendChunk(id, offset, blob, onProgress, signal) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", `/api/upload/${id}`);
      xhr.setRequestHeader("Upload-Offset", offset);
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.upload.onprogress = (e) => onProgress(offset + e.loaded);
      xhr.onload = () => {
        let data = null;
        try { data = JSON.parse(xhr.responseText); } catch { /* handled below */ }
        if (xhr.status < 300 && data?.ok) resolve(data);
        else reject(new ApiError(data?.error?.code || "server_error", data?.error?.message || "The upload failed.", data?.error?.details));
      };
      xhr.onerror = () => reject(new ApiError("offline", OFFLINE));
      xhr.onabort = () => reject(new ApiError("aborted", "Upload cancelled"));
      signal.addEventListener("abort", () => xhr.abort(), { once: true });
      xhr.send(blob);
    });
  },
};

/** Follow a job live. Uses Server-Sent Events and falls back to asking every 2 seconds. Returns a stop function. */
export function watchJob(id, onJob, onGone = () => {}) {
  let stopped = false, timer = null, source = null;
  const poll = async () => {
    if (stopped) return;
    try {
      const job = await api.job(id);
      if (stopped) return;
      onJob(job);
      if (!isBusy(job)) return;
    } catch (err) {
      if (err.code === "not_found") { if (!stopped) onGone(); return; }
    }
    timer = setTimeout(poll, 2000);
  };
  if (window.EventSource) {
    source = new EventSource(`/api/jobs/${id}/events`);
    source.onmessage = (e) => !stopped && onJob(JSON.parse(e.data));
    source.addEventListener("end", () => source.close());
    source.onerror = () => { if (source.readyState === EventSource.CLOSED) poll(); };
  } else poll();
  return () => { stopped = true; clearTimeout(timer); source?.close(); };
}
export const isWorking = (job) => ["queued", "processing"].includes(job.state);
export const isExporting = (job) => ["queued", "rendering"].includes(job.export.state);
export const isBusy = (job) => isWorking(job) || isExporting(job);
