/** The progress/result/error SSE contract in backend/protocols/narrated_progress.py. */
export interface ProgressStage {
  stage: string;
  params: Record<string, string | number>;
}

export class NarratedProgressError extends Error {
  constructor(readonly status: number) {
    super(`Operation failed (${status})`);
  }
}

export async function readNarratedProgress<T>(
  response: Response,
  onProgress: (stage: ProgressStage) => void,
): Promise<T> {
  if (!response.ok) throw new NarratedProgressError(response.status);
  // Accept JSON from servers that have yet to add the streaming option.
  if (!response.headers.get("content-type")?.includes("text/event-stream")) {
    return response.json();
  }
  if (!response.body) throw new Error("Missing progress stream");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw new Error("Progress stream ended without a result");
      buffer += decoder.decode(value, { stream: true });
      let boundary: RegExpExecArray | null;
      while ((boundary = /\r?\n\r?\n/.exec(buffer)) !== null) {
        const lines = buffer.slice(0, boundary.index).split(/\r?\n/);
        buffer = buffer.slice(boundary.index + boundary[0].length);
        const event = lines.find((line) => line.startsWith("event:"))?.slice(6).trim();
        if (event !== "progress" && event !== "result" && event !== "error") continue;

        const payload = JSON.parse(
          lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5)).join("\n"),
        );
        if (event === "result") return payload as T;
        if (event === "error") throw new NarratedProgressError(payload.status);
        if (typeof payload?.stage === "string" && payload.params && typeof payload.params === "object") {
          onProgress(payload);
        }
      }
    }
  } finally {
    try {
      await reader.cancel();
    } catch {
      // The transport can already have failed. Preserve the original error.
    } finally {
      reader.releaseLock();
    }
  }
}
