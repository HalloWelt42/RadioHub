// Umgebung für Tests, die echte Svelte-Effekte brauchen: Bausteine werden wie für den Browser übersetzt, ohne Dokument.
export default {
  name: "browser-ohne-dokument",
  viteEnvironment: "client",
  setup() {
    const g = globalThis as Record<string, unknown>;
    g.window ??= globalThis;
    g.document ??= { visibilityState: "visible", addEventListener() { /* nichts */ }, removeEventListener() { /* nichts */ }, documentElement: { lang: "de", dir: "ltr" } };
    return { teardown() { /* endet mit dem Testlauf */ } };
  },
};
