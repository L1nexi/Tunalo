export interface HistoryEntry<T, L = string> {
  snapshot: T
  label: L
}

export class HistoryStack<T, L = string> {
  private readonly undoEntries: HistoryEntry<T, L>[] = []
  private readonly redoEntries: HistoryEntry<T, L>[] = []
  private readonly maxSize: number
  private readonly clone: (value: T) => T

  constructor(options: { maxSize?: number; clone?: (value: T) => T } = {}) {
    this.maxSize = options.maxSize ?? 30
    this.clone = options.clone ?? ((value) => JSON.parse(JSON.stringify(value)) as T)
  }

  get canUndo(): boolean {
    return this.undoEntries.length > 0
  }

  get canRedo(): boolean {
    return this.redoEntries.length > 0
  }

  get undoCount(): number {
    return this.undoEntries.length
  }

  record(previousSnapshot: T, label: L): void {
    this.undoEntries.push({ snapshot: this.clone(previousSnapshot), label })
    if (this.undoEntries.length > this.maxSize) {
      this.undoEntries.shift()
    }
    this.redoEntries.length = 0
  }

  undo(currentSnapshot: T): HistoryEntry<T, L> | null {
    const entry = this.undoEntries.pop()
    if (!entry) return null
    this.redoEntries.push({ snapshot: this.clone(currentSnapshot), label: entry.label })
    return { snapshot: this.clone(entry.snapshot), label: entry.label }
  }

  redo(currentSnapshot: T): HistoryEntry<T, L> | null {
    const entry = this.redoEntries.pop()
    if (!entry) return null
    this.undoEntries.push({ snapshot: this.clone(currentSnapshot), label: entry.label })
    if (this.undoEntries.length > this.maxSize) {
      this.undoEntries.shift()
    }
    return { snapshot: this.clone(entry.snapshot), label: entry.label }
  }
}
