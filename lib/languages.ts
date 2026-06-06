// Language detection from file extension. Used by lib/github.ts (filter
// reviewable files) and agents/index.ts (pass language to the model).

export interface LanguageSpec {
  language: string;
  extensions: string[];
  // Test/spec patterns to skip (in addition to global skip list).
  testPatterns?: RegExp[];
}

export const LANGUAGES: LanguageSpec[] = [
  {
    language: "TypeScript",
    extensions: [".ts", ".tsx"],
    testPatterns: [/\.test\.tsx?$/, /\.spec\.tsx?$/],
  },
  {
    language: "JavaScript",
    extensions: [".js", ".jsx", ".mjs", ".cjs"],
    testPatterns: [/\.test\.jsx?$/, /\.spec\.jsx?$/],
  },
  {
    language: "Python",
    extensions: [".py"],
    testPatterns: [/(^|\/)test_/, /_test\.py$/],
  },
  { language: "Go", extensions: [".go"], testPatterns: [/_test\.go$/] },
  { language: "Rust", extensions: [".rs"] },
  { language: "Java", extensions: [".java"] },
  { language: "Kotlin", extensions: [".kt", ".kts"] },
  { language: "Ruby", extensions: [".rb"], testPatterns: [/_spec\.rb$/] },
  { language: "PHP", extensions: [".php"] },
  { language: "C#", extensions: [".cs"] },
  { language: "C++", extensions: [".cpp", ".cc", ".cxx", ".hpp", ".hh"] },
  { language: "C", extensions: [".c", ".h"] },
  { language: "Swift", extensions: [".swift"] },
  { language: "Scala", extensions: [".scala"] },
  { language: "Elixir", extensions: [".ex", ".exs"] },
  { language: "Clojure", extensions: [".clj", ".cljs", ".cljc"] },
  { language: "Shell", extensions: [".sh", ".bash", ".zsh"] },
  { language: "Vue", extensions: [".vue"] },
  { language: "Svelte", extensions: [".svelte"] },
  { language: "Dart", extensions: [".dart"] },
  { language: "Lua", extensions: [".lua"] },
  { language: "R", extensions: [".r", ".R"] },
  { language: "SQL", extensions: [".sql"] },
];

// Flat extension list — for fast filter.
export const ALL_REVIEWABLE_EXTENSIONS: string[] = LANGUAGES.flatMap(
  (l) => l.extensions,
);

// Lookup: extension → language name.
const EXT_TO_LANG: Map<string, string> = (() => {
  const m = new Map<string, string>();
  for (const l of LANGUAGES) {
    for (const ext of l.extensions) m.set(ext, l.language);
  }
  return m;
})();

export function detectLanguage(filePath: string): string {
  const dot = filePath.lastIndexOf(".");
  if (dot < 0) return "Unknown";
  const ext = filePath.slice(dot);
  // Compound extensions: .test.ts etc. handled by extension match alone.
  return EXT_TO_LANG.get(ext) ?? EXT_TO_LANG.get(ext.toLowerCase()) ?? "Unknown";
}

const ALL_TEST_PATTERNS: RegExp[] = LANGUAGES.flatMap(
  (l) => l.testPatterns ?? [],
);

export function isTestFile(filePath: string): boolean {
  return ALL_TEST_PATTERNS.some((re) => re.test(filePath));
}
