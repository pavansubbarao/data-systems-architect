// loads a user once and remembers it
export class Cache {
  loads: number = 0; private map = new Map<string, object>();
  safe: boolean; constructor(safe: boolean = false) { this.safe = safe; }
  private wait = new Map<string, Promise<object>>();
  async get(id: string): Promise<object> {
    if (this.map.has(id)) return this.map.get(id)!;
    if (this.safe) { if (!this.wait.has(id)) this.wait.set(id, this.load(id)); return await this.wait.get(id)!; }
    const user = await this.load(id);
    this.map.set(id, user);
    return user;
  }
  private async load(id: string): Promise<object> { this.loads++; await new Promise(r => setTimeout(r, 1)); return { id }; }
}
