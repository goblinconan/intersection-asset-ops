import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/**", "node_modules/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{ts,tsx}"],
    plugins: { "react-hooks": reactHooks },
    languageOptions: {
      ecmaVersion: 2022,
      globals: { ...globals.browser },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // 既有页面存在“effect 内同步 setState 同步 URL 参数”的写法，P1–P2 迁移 Ant Design 时统一改写
      "react-hooks/set-state-in-effect": "off",
      // 依赖数组在既有 hooks 中存在展开写法，保留提示但不阻断门禁
      "react-hooks/exhaustive-deps": "warn",
    },
  },
);
