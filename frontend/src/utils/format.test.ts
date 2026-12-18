import { describe, expect, it } from "vitest";

import { formatDateTime, formatNumber, formatPercent } from "./format";

describe("format 工具", () => {
  it("空值统一显示为占位符", () => {
    expect(formatDateTime(null)).toBe("—");
    expect(formatNumber(undefined)).toBe("—");
  });

  it("无法解析的时间字符串原样返回", () => {
    expect(formatDateTime("not-a-date")).toBe("not-a-date");
  });

  it("百分比按指定小数位输出", () => {
    expect(formatPercent(0.1234)).toBe("12.3%");
    expect(formatPercent(0.1234, 0)).toBe("12%");
  });
});
