import { ReportForm } from "@/components/client";

export const metadata = { title: "제보·신고 — 우리동네레이다" };

export default function ReportPage() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-xl px-4 py-6">
        <h1 className="text-xl font-bold">제보·신고</h1>
        <p className="mt-1 mb-4 text-sm text-muted">
          빠진 행사, 틀린 정보, 주최 측의 정정·게시 중단 요청을 받습니다. 가입하지 않아도 보낼 수
          있습니다.
        </p>
        <ReportForm />
      </div>
    </div>
  );
}
