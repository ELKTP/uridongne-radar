import Link from "next/link";

export const metadata = { title: "없는 주소 — 우리동네레이다" };

/** 없는 주소로 들어왔을 때의 안내. */
export default function NotFound() {
  return (
    <div className="mx-auto flex h-full max-w-[720px] flex-col items-start justify-center gap-4 px-4 py-10 lg:px-8">
      <h1 className="font-print text-[28px] font-extrabold leading-[1.25]">이 주소에는 화면이 없어요</h1>
      <p className="text-[16px] leading-[1.65] text-meta">주소가 바뀌었거나 잘못 적힌 것 같아요. 지도에서 다시 찾아볼 수 있어요.</p>
      <Link href="/" className="inline-flex h-12 items-center rounded-control bg-ink px-5 text-[16px] font-bold text-white">
        지도로 가기
      </Link>
    </div>
  );
}
