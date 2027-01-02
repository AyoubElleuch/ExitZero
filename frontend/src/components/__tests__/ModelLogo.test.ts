import { expect, it } from "vitest";
import { detectModelBrand } from "../ModelLogo";

it("distinguishes the Infron gateway badge from the underlying model", () => {
  expect(detectModelBrand("infron")).toBe("infron");
  expect(detectModelBrand("infron::deepseek/deepseek-v4-flash")).toBe("deepseek");
  expect(detectModelBrand("infron::openai/gpt-4o-mini")).toBe("openai");
});
