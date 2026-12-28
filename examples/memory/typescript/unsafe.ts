import { Cache } from "./src/cache.ts";
export const setup = () => new Cache();
export const a = (c: Cache) => c.get("ana").then(() => {});
export const observe = (c: Cache) => `loaded ${c.loads} time(s)`;
