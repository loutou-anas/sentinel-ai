// Tokens are held in memory only. Reloading or logging out ends this UI session.
let accessToken = null;
let refreshToken = null;
let refreshInFlight = null;
let generation = 0;

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function send(path, options = {}, token = null) {
  const { responseType, ...fetchOptions } = options;
  const headers = { Accept: responseType === "blob" ? "text/csv, application/json" : "application/json", ...options.headers };
  if (options.body && !(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = "Bearer " + token;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch("/api" + path, { ...fetchOptions, headers, signal: controller.signal });
    if (response.ok && responseType === "blob") return response.blob();
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof body.detail === "string" ? body.detail : "Request failed.";
      throw new ApiError(detail, response.status);
    }
    return body;
  } finally {
    clearTimeout(timer);
  }
}

export function clearSession() {
  generation += 1;
  accessToken = null;
  refreshToken = null;
  refreshInFlight = null;
}

export async function signIn(username, password) {
  clearSession();
  const current = generation;
  const tokens = await send("/auth/login/", {
    method: "POST", body: JSON.stringify({ username, password }),
  });
  if (current !== generation) throw new ApiError("Session changed.", 401);
  accessToken = tokens.access;
  refreshToken = tokens.refresh;
  return api("/auth/me/");
}

async function renewAccess() {
  if (!refreshToken) throw new ApiError("Session expired.", 401);
  if (!refreshInFlight) {
    const current = generation;
    const token = refreshToken;
    const request = send("/auth/refresh/", {
      method: "POST", body: JSON.stringify({ refresh: token }),
    }).then((result) => {
      if (current !== generation) throw new ApiError("Session changed.", 401);
      accessToken = result.access;
      return accessToken;
    }).finally(() => {
      if (refreshInFlight === request) refreshInFlight = null;
    });
    refreshInFlight = request;
  }
  return refreshInFlight;
}

export async function api(path, options = {}) {
  const current = generation;
  const token = accessToken;
  try {
    return await send(path, options, token);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || current !== generation) throw error;
    const nextToken = token !== accessToken && accessToken ? accessToken : await renewAccess();
    if (current !== generation) throw new ApiError("Session changed.", 401);
    return send(path, options, nextToken);
  }
}

// SSE uses a fetch response body because native EventSource cannot attach
// our in-memory Authorization header. Never place JWTs into the URL.
export async function openEventStream(signal) {
  const current = generation;
  const fetchStream = (token) => fetch("/api/events/", {
    headers: { Accept: "text/event-stream, application/json", Authorization: "Bearer " + token },
    cache: "no-store",
    signal,
  });
  if (!accessToken) throw new ApiError("Session expired.", 401);
  const token = accessToken;
  let response = await fetchStream(token);
  if (response.status === 401 && current === generation && !signal.aborted) {
    await response.body?.cancel();
    const next = token !== accessToken && accessToken ? accessToken : await renewAccess();
    if (current !== generation || signal.aborted) throw new ApiError("Session changed.", 401);
    response = await fetchStream(next);
  }
  if (current !== generation || signal.aborted) {
    await response.body?.cancel();
    throw new ApiError("Session changed.", 401);
  }
  if (!response.ok || !response.body ||
      !response.headers.get("content-type")?.startsWith("text/event-stream")) {
    await response.body?.cancel();
    throw new ApiError("Realtime stream unavailable.", response.status);
  }
  return response;
}
