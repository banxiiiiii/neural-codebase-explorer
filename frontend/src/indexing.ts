import type { IndexJob } from "./api.js";

export function waitForPoll(milliseconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const abort = () => { clearTimeout(timer); reject(signal.reason); };
    const timer = setTimeout(() => { signal.removeEventListener("abort", abort); resolve(); }, milliseconds);
    signal.addEventListener("abort", abort, { once: true });
  });
}

/** Polling cancellation stops this view's requests; it does not cancel a backend job. */
export async function monitorIndexJob(
  jobId: string,
  getJob: (id: string, signal: AbortSignal) => Promise<IndexJob>,
  onJob: (job: IndexJob) => void,
  signal: AbortSignal,
  wait = waitForPoll,
): Promise<IndexJob> {
  while (true) {
    signal.throwIfAborted();
    const job = await getJob(jobId, signal);
    signal.throwIfAborted();
    onJob(job);
    if (job.status === "COMPLETED" || job.status === "FAILED") return job;
    await wait(350, signal);
  }
}
