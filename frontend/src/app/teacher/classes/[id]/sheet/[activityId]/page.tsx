"use client";

/** 1.1.165 — the activity sheet for every group of a class: download Word, or print.
 *
 *  One page per live join code, built on the server from what students already
 *  see. The screen itself is shared with the activity's own sheet
 *  (`/teacher/activities/[id]/sheet`).
 */

import { useParams } from "next/navigation";
import { useCallback } from "react";

import { TeacherSheetScreen } from "@/components/activity-sheet/TeacherSheetScreen";
import { useT } from "@/i18n";
import { downloadClassActivitySheetWord, getClassActivitySheets } from "@/lib/activitySheetApi";

export default function ActivitySheetPage() {
  const t = useT("ActivitySheetPage");
  const params = useParams();
  const classId = typeof params?.id === "string" ? params.id : "";
  const activityId = typeof params?.activityId === "string" ? params.activityId : "";

  const load = useCallback(() => getClassActivitySheets(classId, activityId), [classId, activityId]);
  const downloadWord = useCallback(
    () => downloadClassActivitySheetWord(classId, activityId),
    [classId, activityId],
  );

  return (
    <TeacherSheetScreen
      load={load}
      downloadWord={downloadWord}
      backHref={`/teacher/classes/${encodeURIComponent(classId)}`}
      backLabel={t("breadcrumb")}
      blankSubtitle={t("subtitleNoGroups")}
    />
  );
}
