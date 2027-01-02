import React from "react";

export type BrandKey =
  | "deepseek"
  | "kimi"
  | "moonshot"
  | "claude"
  | "anthropic"
  | "openai"
  | "gemini"
  | "gemma"
  | "google"
  | "meta"
  | "qwen"
  | "mistral"
  | "grok"
  | "xai"
  | "cohere"
  | "zhipu"
  | "zai"
  | "minimax"
  | "nova"
  | "aws"
  | "microsoft"
  | "nvidia"
  | "perplexity"
  | "ai21"
  | "yi"
  | "stepfun"
  | "bytedance"
  | "doubao"
  | "hunyuan"
  | "tencent"
  | "baidu"
  | "wenxin"
  | "ibm"
  | "nous"
  | "dolphin"
  | "arcee"
  | "liquid"
  | "inception"
  | "reka"
  | "inflection"
  | "internlm"
  | "snowflake"
  | "openrouter"
  | "vercel"
  | "infron"
  | "ollama"
  | "huggingface"
  | "generic";

// White-on-transparent monochrome icons that should invert on light themes (Alabaster)
const MONO_BRANDS = new Set<BrandKey>([
  "openai",
  "moonshot",
  "anthropic",
  "grok",
  "xai",
  "zai",
  "ibm",
  "nous",
  "dolphin",
  "liquid",
  "inception",
  "reka",
  "inflection",
  "vercel",
  "infron",
  "ollama",
]);

const BRAND_RULES: Array<{ brand: BrandKey; patterns: RegExp }> = [
  { brand: "deepseek", patterns: /deepseek|\bds-v/ },
  { brand: "kimi", patterns: /kimi|\bk2\.|\bk3\./ },
  { brand: "moonshot", patterns: /moonshot/ },
  { brand: "claude", patterns: /claude/ },
  { brand: "anthropic", patterns: /anthropic/ },
  { brand: "openai", patterns: /openai|gpt|chatgpt|\bo1\b|\bo3\b|\bo4\b|\bo1-|\bo3-|\bo4-|\/o1|\/o3|\/o4|codex|davinci/ },
  { brand: "gemini", patterns: /gemini/ },
  { brand: "gemma", patterns: /gemma/ },
  { brand: "google", patterns: /google|palm|learnlm/ },
  { brand: "meta", patterns: /llama|meta-llama|\bmeta\// },
  { brand: "qwen", patterns: /qwen|qwq|alibaba|tongyi/ },
  { brand: "mistral", patterns: /mistral|mixtral|codestral|pixtral|ministral|devstral|magistral|mathstral/ },
  { brand: "grok", patterns: /grok/ },
  { brand: "xai", patterns: /x-ai|\bxai\b/ },
  { brand: "cohere", patterns: /cohere|command-|\bcommand\b|\baya-/ },
  { brand: "zai", patterns: /z-ai/ },
  { brand: "zhipu", patterns: /\bglm|zhipu|chatglm|codegeex/ },
  { brand: "minimax", patterns: /minimax|abab/ },
  { brand: "nova", patterns: /\bnova-|\/nova|\bnova\b/ },
  { brand: "aws", patterns: /amazon|bedrock|titan/ },
  { brand: "microsoft", patterns: /microsoft|\bphi-|\/phi|wizardlm|\bmai-/ },
  { brand: "nvidia", patterns: /nvidia|nemotron/ },
  { brand: "perplexity", patterns: /perplexity|sonar/ },
  { brand: "ai21", patterns: /ai21|jamba|jurassic/ },
  { brand: "yi", patterns: /01-ai|\byi-|\/yi\b/ },
  { brand: "stepfun", patterns: /stepfun|\bstep-|\/step/ },
  { brand: "doubao", patterns: /doubao/ },
  { brand: "bytedance", patterns: /bytedance|ui-tars|\bseed-/ },
  { brand: "hunyuan", patterns: /hunyuan/ },
  { brand: "tencent", patterns: /tencent/ },
  { brand: "wenxin", patterns: /ernie|wenxin/ },
  { brand: "baidu", patterns: /baidu/ },
  { brand: "ibm", patterns: /\bibm\b|granite/ },
  { brand: "nous", patterns: /\bnous|hermes/ },
  { brand: "dolphin", patterns: /dolphin|cognitivecomputations/ },
  { brand: "arcee", patterns: /arcee|virtuoso|trinity/ },
  { brand: "liquid", patterns: /liquid|\blfm-/ },
  { brand: "inception", patterns: /inception|mercury/ },
  { brand: "reka", patterns: /\breka\b|reka-/ },
  { brand: "inflection", patterns: /inflection/ },
  { brand: "internlm", patterns: /internlm|internvl/ },
  { brand: "snowflake", patterns: /snowflake|arctic/ },
  { brand: "ollama", patterns: /ollama/ },
  { brand: "huggingface", patterns: /huggingface|hugging-face|allenai|olmo|molmo|tulu/ },
  { brand: "openrouter", patterns: /openrouter/ },
  { brand: "vercel", patterns: /\bvercel\b/ },
  { brand: "infron", patterns: /^infron\b/ },
];

export function detectModelBrand(modelId?: string, label?: string): BrandKey {
  const hay = `${modelId || ""} ${label || ""}`.toLowerCase();
  if (!hay.trim()) return "generic";
  for (const rule of BRAND_RULES) {
    if (rule.patterns.test(hay)) return rule.brand;
  }
  return "generic";
}

interface ModelLogoProps {
  modelId?: string;
  label?: string;
  size?: number;
  className?: string;
}

const BASE = (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");

export const ModelLogo: React.FC<ModelLogoProps> = ({
  modelId,
  label,
  size = 15,
  className = "",
}) => {
  const brand = detectModelBrand(modelId, label);

  if (brand === "generic") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        className={`model-logo-svg ${className}`.trim()}
        aria-hidden="true"
      >
        <polygon
          points="12,3.5 19.5,7.8 19.5,16.2 12,20.5 4.5,16.2 4.5,7.8"
          stroke="currentColor"
          strokeWidth="1.8"
          opacity="0.72"
        />
        <circle cx="12" cy="12" r="2.3" fill="currentColor" opacity="0.72" />
      </svg>
    );
  }

  const isMono = MONO_BRANDS.has(brand);
  return (
    <img
      src={`${BASE}/logos/${brand}.png`}
      alt=""
      width={size}
      height={size}
      loading="lazy"
      decoding="async"
      className={`model-logo-img ${isMono ? "mono" : ""} ${className}`.trim()}
      aria-hidden="true"
    />
  );
};
