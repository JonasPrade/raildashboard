// Minimal Node typings for geometryReview.test.ts only (the project does not depend on
// @types/node and a new dependency is not worth it for reading one file).
declare module "node:fs" {
    const fs: { readFileSync(path: string, encoding: "utf8"): string };
    export default fs;
}
declare module "node:path" {
    const path: { resolve(...parts: string[]): string; join(...parts: string[]): string };
    export default path;
}
declare const __dirname: string;
declare const process: { env: Record<string, string | undefined> };
