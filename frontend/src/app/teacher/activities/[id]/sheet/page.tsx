"use client";

/** The activity's own sheet, from the library's ⋯ menu and the editor (2026-12-08).
 *
 *  No class behind it, so there are no join codes: one page with the code left
 *  blank to write in. A class's sheet (`/teacher/classes/[id]/sheet/[activityId]`)
 *  is the one with a page per group.
 */

import { useParams } from "next/navigation";
import { useCallback } from "react";

import { TeacherSheetScreen } from "@/components/activity-sheet/TeacherSheetScreen";
import { useT } from "@/i18n";
import { downloadActivitySheetWord, getActivitySheet } from "@/lib/activitySheetApi";

export default function ActivityOwnSheetPage() {
  const t = useT("ActivitySheetPage");
  const params = useParams();
  const activityId = typeof params?.id === "string" ? params.id : "";

  const load = useCallback(() => getActivitySheet(activityId), [activityId]);
  const downloadWord = useCallback(() => downloadActivitySheetWord(activityId), [activityId]);

  return (
    <TeacherSheetScreen
      load={load}
      downloadWord={downloadWord}
      backHref={`/teacher/activities/${encodeURIComponent(activityId)}`}
      backLabel={t("breadcrumbActivity")}
      blankSubtitle={t("subtitleActivity")}
    />
  );
}
