import { chatJson, type TokenUsage } from "@/lib/openai";
import {
  agentAnalysisSchema,
  type AgentAnalysis,
  type Issue,
  type IssueCategory,
} from "@/lib/schemas/issue";
import { withLineNumbers } from "@/lib/lineNumbers";
import { detectLanguage } from "@/lib/languages";
import { cleanCodePrompt } from "@/lib/prompts/cleanCode";
import { performancePrompt } from "@/lib/prompts/performance";
import { securityPrompt } from "@/lib/prompts/security";
import { testingPrompt } from "@/lib/prompts/testing";
import { architecturePrompt } from "@/lib/prompts/architecture";

export interface Agent {
  category: IssueCategory;
  label: string;
  analyze(
    code: string,
    filePath: string,
    lineOffset?: number,
    usage?: TokenUsage,
  ): Promise<AgentAnalysis>;
}

function createAgent(
  category: IssueCategory,
  label: string,
  systemPrompt: string,
): Agent {
  return {
    category,
    label,
    async analyze(code, filePath, lineOffset = 1, usage) {
      const numbered = withLineNumbers(code, lineOffset);
      const language = detectLanguage(filePath);
      const result = await chatJson<AgentAnalysis>({
        system: systemPrompt,
        user: `filePath: ${filePath}\nlanguage: ${language}\n\nApply your domain expertise to ${language} idioms and pitfalls specifically.\n\n--- begin source (with line-number prefixes — these ARE the real source line numbers) ---\n${numbered}\n--- end source ---`,
        usage,
        responseSchema: agentAnalysisSchema as unknown as Parameters<
          typeof chatJson<AgentAnalysis>
        >[0]["responseSchema"],
      });
      // Force category + filePath onto every issue — defense against drift/hallucination.
      const issues: Issue[] = result.issues.map((i) => ({
        ...i,
        category,
        filePath,
      }));
      // Post-process penalty: LLMs drift generous even with rubric anchors.
      // Subtract weight per high/critical issue the agent itself reported.
      // critical=1.5, high=1.0, medium=0.4, low=0.
      const penalty =
        1.5 * issues.filter((i) => i.severity === "critical").length +
        1.0 * issues.filter((i) => i.severity === "high").length +
        0.4 * issues.filter((i) => i.severity === "medium").length;
      const score = Math.max(
        1,
        Math.min(10, Math.round(result.score - penalty)),
      );
      return { score, issues };
    },
  };
}

export const cleanCodeAgent = createAgent(
  "cleanCode",
  "Clean Code",
  cleanCodePrompt,
);
export const performanceAgent = createAgent(
  "performance",
  "Performance",
  performancePrompt,
);
export const securityAgent = createAgent(
  "security",
  "Security",
  securityPrompt,
);
export const testingAgent = createAgent("testing", "Testing", testingPrompt);
export const architectureAgent = createAgent(
  "architecture",
  "Architecture",
  architecturePrompt,
);

export const ALL_AGENTS: Agent[] = [
  cleanCodeAgent,
  performanceAgent,
  securityAgent,
  testingAgent,
  architectureAgent,
];
