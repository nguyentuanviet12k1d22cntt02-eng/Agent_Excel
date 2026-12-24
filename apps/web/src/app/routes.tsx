import { Suspense } from "react";
import type { RouteObject } from "react-router";

import { Loading } from "@/components/Loading";

import { ClassDetailPage } from "@/features/accounts/ClassDetailPage";
import { ClassesPage } from "@/features/accounts/ClassesPage";
import { UsersPage } from "@/features/accounts/UsersPage";
import { AiSettingsPage } from "@/features/ai-settings/AiSettingsPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RequireAuth, RequireRole } from "@/features/auth/RequireAuth";
import { ExerciseCreatePage } from "@/features/materials/ExerciseCreatePage";
import { ExerciseDetailPage } from "@/features/materials/ExerciseDetailPage";
import { ExercisesPage } from "@/features/materials/ExercisesPage";
import { TextbooksPage } from "@/features/materials/TextbooksPage";

import { HomePage } from "./HomePage";
import { Layout } from "./Layout";
import { ManualScriptEditorPage, ScriptEditorPage } from "./lazyPages";
import { NotFoundPage } from "./NotFoundPage";

export interface RouteHandle {
  wide?: boolean; // trang cần cả bề ngang màn hình (trình sửa kịch bản)
  hideTopbar?: boolean; // ẩn thanh điều hướng chung để trình soạn vừa khít 100vh
}

export const routes: RouteObject[] = [
  { path: "/login", element: <LoginPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Layout />,
        children: [
          { index: true, element: <HomePage /> },
          { path: "exercises", element: <ExercisesPage /> },
          { path: "exercises/new", element: <ExerciseCreatePage /> },
          { path: "exercises/:exerciseId", element: <ExerciseDetailPage /> },
          {
            path: "exercises/:exerciseId/compose",
            element: (
              <Suspense fallback={<Loading />}>
                <ManualScriptEditorPage />
              </Suspense>
            ),
            handle: { wide: true, hideTopbar: true } satisfies RouteHandle,
          },
          { path: "textbooks", element: <TextbooksPage /> },
          { path: "classes", element: <ClassesPage /> },
          { path: "classes/:classId", element: <ClassDetailPage /> },
          {
            element: <RequireRole roles={["admin"]} />,
            children: [
              { path: "users", element: <UsersPage /> },
              { path: "ai-settings", element: <AiSettingsPage /> },
            ],
          },
          {
            path: "scripts/:versionId",
            element: (
              <Suspense fallback={<Loading />}>
                <ScriptEditorPage />
              </Suspense>
            ),
            handle: { wide: true, hideTopbar: true } satisfies RouteHandle,
          },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
