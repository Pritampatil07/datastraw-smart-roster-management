import "@testing-library/jest-dom/vitest";

const memory = new Map<string, string>();
const memoryStorage: Storage = {
  get length() {
    return memory.size;
  },
  clear: () => memory.clear(),
  getItem: (key) => (memory.has(key) ? memory.get(key)! : null),
  key: (index) => Array.from(memory.keys())[index] ?? null,
  removeItem: (key) => memory.delete(key),
  setItem: (key, value) => memory.set(key, String(value)),
};
Object.defineProperty(globalThis, "localStorage", { value: memoryStorage, configurable: true });

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
Object.defineProperty(globalThis, "ResizeObserver", { value: ResizeObserverStub, configurable: true });
