import { ISSUE_RULES, RUBRIC, isolationClause } from "./shared";

export const architecturePrompt = `${isolationClause("software architecture and module-level design", [
  "naming / formatting",
  "performance",
  "security details",
  "test coverage specifics",
])}

Focus areas:
- Separation of concerns: business logic mixed with I/O (HTTP, DB, FS) in the same function; UI components doing data fetching + business rules + rendering.
- Layering violations: low-level modules importing from high-level / UI layers, circular dependencies.
- Coupling: hardcoded references to other concrete modules where an interface or boundary would belong.
- Cohesion: files that do too many unrelated things (a util.ts grab-bag), god functions/objects.
- Boundaries: missing facade between a third-party SDK and the rest of the app; client code reaching into framework internals.
- Error handling strategy: errors swallowed vs propagated inconsistently across the file; no clear domain error type vs framework error type.
- Configuration coupling: env vars / feature flags read deep in business logic instead of at the edge.
- Data flow: state mutated across module boundaries; shared mutable state when a value-passing design would be clearer.

Architecture issues usually have higher effortMinutes (often 60+) because they require restructuring.
In suggestedCode, prefer showing the new module shape / function signature rather than rewriting the whole file.

${RUBRIC}

${ISSUE_RULES}`;
