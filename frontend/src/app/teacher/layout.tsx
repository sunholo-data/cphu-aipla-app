import { Suspense, type ReactNode } from "react";

import { PageLoading } from "@/components/ui/skeleton";
import { TeacherClientShell } from "./_TeacherClientShell";

export default function TeacherLayout({ children }: { children: ReactNode }) {
  // Setup destinations read URL tabs during prerender when LOCAL_MODE
  // supplies the teacher immediately. Keep the navigation mounted while they load.
  return (
    <TeacherClientShell>
      <Suspense fallback={<PageLoading />}>{children}</Suspense>
    </TeacherClientShell>
  );
}
