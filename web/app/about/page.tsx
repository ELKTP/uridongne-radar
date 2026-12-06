import Link from "next/link";
import { Metrics } from "@/components/client";
import { FootLinks, PageHead } from "@/components/ui";

export const metadata = { title: "서비스 안내 — 우리동네레이다" };

const PRINCIPLES: [string, string][] = [
  ["주최 측 공지를 먼저 찾아요", "행사마다 주최·주관·장소 운영 주체가 올린 공식 안내를 찾고, 일시·장소를 그 공지와 대조합니다. 공공 API로 받은 기관 등록 정보도 여기에 속합니다."],
  ["확인한 만큼만 표시해요", "대조를 마친 항목은 ‘공지확인’, 주최 측 공지는 찾지 못했지만 서로 독립된 여러 곳에서 언급된 항목은 지우지 않고 ‘공지 확인불가’로 알립니다. 점선 테두리로 구별합니다."],
  ["틀린 정보는 사람이 다시 봐요", "제보·신고가 들어오면 운영자가 원문을 직접 확인한 뒤 고칩니다. 주최 측의 요청은 접수 후 24시간 안에 처리합니다."],
];
const FACTS: [string, string][] = [
  ["누가 운영하나요", "대학원 수업 프로젝트로 개인이 운영하는 비영리 시범 서비스입니다. 정부나 지자체의 서비스가 아닙니다. 광고를 싣지 않고, 게시·순서·추천에 대가를 받지 않습니다."],
  ["무엇을 보여 주나요", "서울·경기·인천의 공공 행사·프로그램, 복지·혜택, 공공 공간과 사유 공간의 민간 행사를 모아 지도에 보여 줍니다. 여기서 혜택은 정부·지자체가 주는 지원금·감면·서비스 같은 공공 혜택을 말하며, 가게의 할인·쿠폰은 싣지 않습니다. 서울 종로구는 시범 지역으로 가장 촘촘하게 모으고, 그 밖의 지역은 공공 자료와 대표 장소를 중심으로 모읍니다. 집회·시위는 싣지 않습니다."],
  ["하지 않는 것", "신청을 대행하지 않습니다. 주민등록번호·계좌·인증서를 요구하지 않습니다. 혜택을 받을 수 있는지 자격을 판정하지 않으며, 대상 요건은 원문 문장을 그대로 옮깁니다."],
  ["준비 중인 기능", "알림(웹 푸시), 게시판·SNS의 자동 수집 확대는 준비 중입니다. 지금은 로그인 후 찜, 관심 지역·관심 스팟·관심 분야 설정, 캘린더로 내보내기를 쓸 수 있습니다. 관심 스팟·분야와 맞는 항목은 목록에서 먼저 보이며, 이 순서는 정해진 규칙으로만 계산합니다."],
];

function Texts({ title, rows }: { title: string; rows: [string, string][] }) {
  return (
    <section className="rounded-card bg-surface p-4 lg:p-5">
      <h2 className="text-[19px] font-bold">{title}</h2>
      {rows.map(([head, body]) => (
        <div key={head} className="mt-4">
          <h3 className="text-[16px] font-bold">{head}</h3>
          <p className="mt-1 max-w-[34em] text-[16px] leading-[1.65] text-meta">{body}</p>
        </div>
      ))}
    </section>
  );
}

export default function AboutPage() {
  return (
    <div className="flex h-full flex-col">
      <PageHead title="서비스 안내" kicker="정보를 모으고 확인하는 방법" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-[720px] space-y-3 px-4 py-4 lg:max-w-[1200px] lg:space-y-4 lg:px-8 lg:py-6">
          {/* 처음 온 사람이 먼저 읽을 것(무엇을 하는 서비스인가)을 위에, 운영 현황은 그 아래에 둔다 */}
          <div className="grid gap-3 lg:grid-cols-2 lg:items-start lg:gap-4">
            <Texts title="이 서비스는" rows={FACTS} />
            <Texts title="수집 원칙" rows={PRINCIPLES} />
          </div>
          <Metrics />
          <p className="px-1 text-[15px] font-bold">모든 항목은 참여 전에 원문을 확인해 주세요.</p>
          <div className="on-dark flex flex-wrap items-center gap-3 rounded-card bg-blue p-4 text-white lg:p-5">
            <p className="min-w-0 flex-1 text-[17px] font-bold leading-[1.4]">틀린 정보나 빠진 행사를 봤나요?</p>
            <Link href="/report" className="inline-flex h-12 shrink-0 items-center rounded-control bg-surface px-4 text-[16px] font-bold text-ink">
              제보·신고
            </Link>
          </div>
          <FootLinks />
        </div>
      </div>
    </div>
  );
}
