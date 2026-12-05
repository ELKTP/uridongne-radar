import { ReportForm } from "@/components/client";
import { FootLinks, PageHead } from "@/components/ui";

export const metadata = { title: "제보·신고 — 우리동네레이다" };

export default function ReportPage() {
  return (
    <div className="flex h-full flex-col">
      <PageHead title="제보·신고" kicker="빠진 행사 알리기 · 틀린 정보 고치기" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-[560px] space-y-3 px-4 py-4 lg:py-8">
          <ReportForm />
          <p className="px-1 text-[14px] leading-[1.5] text-sub">가입하지 않아도 보낼 수 있어요. 보낸 내용은 운영자만 봅니다. 따로 답장을 드리지는 않고, 운영자가 원문을 확인한 뒤 해당 항목을 고칩니다.</p>
          <FootLinks />
        </div>
      </div>
    </div>
  );
}
