import type { LocaleMode } from "@/i18n";
import type { EnvironmentInfo } from "@/lib/environment";

export type FeedbackScreen =
  | "classes" | "class" | "activities" | "newActivity" | "editActivity"
  | "insights" | "materials" | "sims" | "settings" | "programme" | "research"
  | "tutors" | "reports" | "teacher" | "lessons" | "chat";

export const TOPICS = ["navigation", "clarity", "layout", "speed", "tools"] as const;
export type Rating = "good" | "bad";
export type Feedback = {
  screen: FeedbackScreen;
  rating: Rating;
  topic: (typeof TOPICS)[number] | null;
  comment: string;
  language: LocaleMode;
  viewport: "wide" | "narrow";
};
export type FeedbackReview = Feedback & { submittedAt: string };

export function feedbackEnabled(info: EnvironmentInfo | null) {
  return info?.env === "dev" || info?.env === "test" || info?.env === "local";
}

// Map to the server's closed vocabulary. Never use a page title, class name,
// activity identifier, group code, URL or unrecognised segment as a fallback.
export function teacherFeedbackScreen(path: string): FeedbackScreen {
  const [, root, area, detail] = path.split(/[?#]/)[0].split("/");
  if (root !== "teacher") return "teacher";
  switch (area) {
    case "classes": return detail ? "class" : "classes";
    case "activities": return !detail ? "activities" : detail === "new" ? "newActivity" : "editActivity";
    case "research": return detail === "frameworks" ? "tutors" : "research";
    case "insights":
    case "materials":
    case "sims":
    case "settings":
    case "programme":
    case "reports":
      return area;
    default: return "teacher";
  }
}
