import { RETRY_DELAY_MS, retryableError, retryDue, type RetryFailure } from './retryPolicy';

export class RetryCache<T> {
  readonly values = new Map<string, T | 'error'>();
  readonly inflight = new Map<string, Promise<void>>();
  readonly failures = new Map<string, RetryFailure>();
  version = 0;
  private listeners = new Set<() => void>();
  constructor(private load: (id: string) => Promise<T>, private now = Date.now) {}
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => this.listeners.delete(listener); };
  snapshot = () => this.version;
  private emit() { this.version++; this.listeners.forEach(listener => listener()); }

  ensure(id: string, manual = false): Promise<void> {
    const running = this.inflight.get(id);
    if (running) return running;
    const failure = this.failures.get(id);
    if ((this.values.has(id) && this.values.get(id) !== 'error') ||
      (failure && !retryDue(failure, this.now(), manual))) return Promise.resolve();
    const promise = Promise.resolve().then(() => this.load(id)).then(value => {
      this.values.set(id, value); this.failures.delete(id);
    }).catch(error => {
      this.values.set(id, 'error');
      this.failures.set(id, { attempts: (failure?.attempts ?? 0) + 1,
        nextTry: this.now() + RETRY_DELAY_MS, retryable: retryableError(error) });
    }).finally(() => { this.inflight.delete(id); this.emit(); });
    this.inflight.set(id, promise); this.emit();
    return promise;
  }
}
