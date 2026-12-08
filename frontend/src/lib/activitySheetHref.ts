/** Where "Print sheet" goes (1.1.165).
 *
 *  With a class the activity runs in, the class sheet: a page per live group,
 *  each with its join code. Without one, the activity's own sheet: one page
 *  with the code left blank.
 */
export function activitySheetHref(activityId: string, classId?: string): string {
  const id = encodeURIComponent(activityId);
  return classId
    ? `/teacher/classes/${encodeURIComponent(classId)}/sheet/${id}`
    : `/teacher/activities/${id}/sheet`;
}
