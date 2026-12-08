import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useGroupSession } from "@/hooks/useGroupSession";
import { resolveGroupSession } from "@/lib/groupSessionApi";

vi.mock("@/lib/groupSessionApi", () => ({
  resolveGroupSession: vi.fn(),
}));

const resolveMock = vi.mocked(resolveGroupSession);

describe("useGroupSession (1.1.167 M1)", () => {
  beforeEach(() => {
    resolveMock.mockReset();
  });

  it("re-resolves when the group identity changes", async () => {
    resolveMock
      .mockResolvedValueOnce({ sessionId: "sess-p1", created: false })
      .mockResolvedValueOnce({ sessionId: "sess-p2", created: true });

    const { result, rerender } = renderHook(
      ({ identityKey }) => useGroupSession(true, "concept-dialogue", "act-1", identityKey),
      { initialProps: { identityKey: "anon-preview1" } },
    );

    await waitFor(() => {
      expect(result.current.session?.sessionId).toBe("sess-p1");
    });

    rerender({ identityKey: "anon-preview2" });

    // Never hands back P1's session once identity changed.
    expect(result.current.session).toBeNull();

    await waitFor(() => {
      expect(result.current.session?.sessionId).toBe("sess-p2");
    });
    expect(resolveMock).toHaveBeenCalledTimes(2);
  });
});
