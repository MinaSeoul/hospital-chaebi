interface StorageAdapter {
  read(name: string): Promise<string | null>;
  write(name: string, text: string): Promise<void>;
}

export class LocalStorageGuard {
  private blocked = new Set<string>();
  private pending = new Map<string, string>();
  private failed = new Set<string>();
  private queues = new Map<string, Promise<void>>();
  private listeners = new Set<() => void>();
  private state = { readFailed: false, writeFailed: false };
  constructor(private adapter: StorageAdapter, private validate?: (text: string) => void) {}
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => this.listeners.delete(listener); };
  snapshot = () => this.state;
  private emit() {
    this.state = { readFailed: this.blocked.size > 0,
      writeFailed: this.failed.size > 0 };
    this.listeners.forEach(listener => listener());
  }
  async read(name: string): Promise<string | null> {
    try {
      const text = await this.adapter.read(name);
      if (text !== null) this.validate?.(text);
      return text;
    }
    catch { this.blocked.add(name); this.emit(); return null; }
  }
  write(name: string, text: string): Promise<void> {
    this.pending.set(name, text);
    const job = (this.queues.get(name) ?? Promise.resolve()).then(async () => {
      // 읽기에 실패한 파일은 초기 상태로 덮어쓰지 않는다.
      if (this.blocked.has(name) || this.pending.get(name) !== text) return;
      try {
        await this.adapter.write(name, text);
        if (this.pending.get(name) === text) this.pending.delete(name);
        this.failed.delete(name);
      } catch { this.failed.add(name); }
      this.emit();
    });
    this.queues.set(name, job);
    return job;
  }
  async retry(): Promise<void> {
    await Promise.all([...this.pending].filter(([name]) => !this.blocked.has(name)).map(([name, text]) => this.write(name, text)));
  }
}
